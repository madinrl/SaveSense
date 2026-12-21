"""Local MiniLM embeddings for queries, item notes, and OCR passages."""
from __future__ import annotations

import json
import re
import sqlite3
import sys
from collections.abc import Callable
from contextlib import AbstractContextManager
from functools import lru_cache
from pathlib import Path
from typing import Any

from savesense.core.types import Payload

MODEL_VERSION = "minilm-l6-5641a78-passages-v2"
MIN_SIMILARITY = 0.40
MODEL_ROOT = Path(__file__).resolve().parent / "data" / "semantic"
QUERY_INTRO = re.compile(
    r"^(?:(?:can you |please )?(?:find|show me|look for|search for)|"
    r"i(?:'m| am) looking for|where(?:'s| is) that|what was that)\s+(?:that |the |my )?",
    re.IGNORECASE,
)


class SemanticSearch:
    def __init__(self, model_root: Path = MODEL_ROOT) -> None:
        deps = str(model_root / "deps")
        if deps not in sys.path:
            sys.path.insert(0, deps)
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.np = np
        self.tokenizer = Tokenizer.from_file(str(model_root / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=192)
        self.tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(model_root / "model.onnx"), sess_options=options, providers=["CPUExecutionProvider"]
        )
        self.input_names = [field.name for field in self.session.get_inputs()]

    def embed(self, texts):
        encoded = self.tokenizer.encode_batch(texts)
        inputs = {
            "input_ids": self.np.asarray([row.ids for row in encoded], dtype="int64"),
            "attention_mask": self.np.asarray([row.attention_mask for row in encoded], dtype="int64"),
            "token_type_ids": self.np.asarray([row.type_ids for row in encoded], dtype="int64"),
        }
        hidden = self.session.run(["last_hidden_state"], {name: inputs[name] for name in self.input_names})[0]
        mask = inputs["attention_mask"][:, :, None].astype("float32")
        pooled = (hidden * mask).sum(axis=1) / mask.sum(axis=1).clip(min=1)
        return pooled / self.np.linalg.norm(pooled, axis=1, keepdims=True).clip(min=1e-8)

    @lru_cache(maxsize=64)
    def query_vector(self, query: str) -> Any:
        description = QUERY_INTRO.sub("", query.strip(), count=1)
        return self.embed([description or query])[0]

    def best_match(self, query_vector: Any, vectors: bytes, passages: list[Payload]) -> tuple[float, Payload]:
        matrix = self.np.frombuffer(vectors, dtype="<f4").reshape((len(passages), -1))
        scores = matrix @ query_vector
        best = int(scores.argmax())
        return float(scores[best]), passages[best]


def configured() -> bool:
    return all((MODEL_ROOT / name).is_file() for name in ("model.onnx", "tokenizer.json"))


def chunks(text):
    words = text.split()
    for start in range(0, len(words), 75):
        yield " ".join(words[start:start + 95])
        if start + 95 >= len(words):
            break


def item_passages(row):
    label = row["title"]
    texts = [label + (". " + row["note"].split("\n", 1)[0][:360] if row["note"] else "")]
    passages = [{"page": None, "text": row["note"][:190] or label}]
    for fragment in chunks(row["note"]):
        texts.append(fragment)
        passages.append({"page": None, "text": fragment[:190]})
    for fragment in chunks(row["link_text"] or ""):
        texts.append(fragment)
        passages.append({"page": None, "text": fragment[:190], "source": "web"})
    for page in json.loads(row["ocr_pages"] or "[]"):
        for fragment in chunks(page["text"]):
            texts.append(fragment)
            passages.append({"page": page["number"], "text": fragment[:190]})
    return texts, passages


def index_next(connect: Callable[[], AbstractContextManager[sqlite3.Connection]], engine: SemanticSearch) -> bool:
    with connect() as db:
        item = db.execute("""
            SELECT items.id, items.title, items.note, ocr.pages AS ocr_pages, link.text AS link_text,
                   CASE WHEN ocr.status = 'ready' THEN 1 ELSE 0 END AS ocr_ready
            FROM items
            LEFT JOIN attachment_ocr AS ocr ON ocr.item_id = items.id
            LEFT JOIN link_contents AS link ON link.item_id = items.id
            LEFT JOIN semantic_index AS sem ON sem.item_id = items.id
            WHERE sem.item_id IS NULL OR sem.model_version <> ?
                OR sem.ocr_ready <> CASE WHEN ocr.status = 'ready' THEN 1 ELSE 0 END
            ORDER BY items.created DESC LIMIT 1
        """, (MODEL_VERSION,)).fetchone()
    if not item:
        return False

    texts, passages = item_passages(item)
    vectors = b"".join(engine.embed(texts[start:start + 16]).astype("<f4").tobytes()
                       for start in range(0, len(texts), 16))
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        current = db.execute("""
            SELECT items.title, items.note, ocr.pages AS ocr_pages, link.text AS link_text,
                   CASE WHEN ocr.status = 'ready' THEN 1 ELSE 0 END AS ocr_ready
            FROM items LEFT JOIN attachment_ocr AS ocr ON ocr.item_id = items.id
            LEFT JOIN link_contents AS link ON link.item_id = items.id WHERE items.id = ?
        """, (item["id"],)).fetchone()
        if not current or any(current[key] != item[key] for key in current.keys()):
            return True
        db.execute("""
            INSERT INTO semantic_index (item_id, model_version, ocr_ready, vectors, passages)
            SELECT id, ?, ?, ?, ? FROM items WHERE id = ?
            ON CONFLICT(item_id) DO UPDATE SET model_version = excluded.model_version,
                ocr_ready = excluded.ocr_ready, vectors = excluded.vectors, passages = excluded.passages
            WHERE semantic_index.model_version <> excluded.model_version
                OR semantic_index.ocr_ready <= excluded.ocr_ready
        """, (MODEL_VERSION, item["ocr_ready"], vectors, json.dumps(passages), item["id"]))
    return True
