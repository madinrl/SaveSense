"""Answer questions by extracting and citing text already saved in the library."""
from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import TYPE_CHECKING

from savesense.core.types import Payload

if TYPE_CHECKING:
    from semantic import SemanticSearch
import re
import sys

from semantic import MODEL_ROOT, chunks

CHAT_ROOT = MODEL_ROOT.parent / "chat"
PAGE_QUERY = re.compile(r"\bpage\s+(\d{1,5})\b", re.IGNORECASE)
FOLLOW_UP = re.compile(r"^(?:and\b|(?:what|when|where|who|how)\b.{0,48}\b(?:it|that|this|they|those)\b)", re.IGNORECASE)
TOPIC_WORDS = set("about after and ask can could did do does find from give have inside into item items know me my of on one page pdf saved says say show summarize tell text the their there they this those what when where which who why will with would you".split())
ANSWER_MARGIN = 2.0


def chat_configured() -> bool:
    return all((CHAT_ROOT / name).is_file() for name in ("model.onnx", "tokenizer.json"))


class LibraryReader:
    def __init__(self) -> None:
        deps = str(MODEL_ROOT / "deps")
        if deps not in sys.path:
            sys.path.insert(0, deps)
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.np = np
        self.tokenizer = Tokenizer.from_file(str(CHAT_ROOT / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=384, strategy="only_second")
        self.tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(CHAT_ROOT / "model.onnx"), sess_options=options,
                                            providers=["CPUExecutionProvider"])
        self.inputs = [value.name for value in self.session.get_inputs()]

    def extract(self, question, passages):
        bounded_question = question.encode("utf-8")[:248].decode("utf-8", errors="ignore")
        encoded = self.tokenizer.encode_batch([(bounded_question, source["text"]) for source in passages])
        inputs = {
            "input_ids": self.np.asarray([row.ids for row in encoded], dtype="int64"),
            "attention_mask": self.np.asarray([row.attention_mask for row in encoded], dtype="int64"),
            "token_type_ids": self.np.asarray([row.type_ids for row in encoded], dtype="int64"),
        }
        starts, ends = self.session.run(["start_logits", "end_logits"], {name: inputs[name] for name in self.inputs})
        answers = []
        for source, row, start, end in zip(passages, encoded, starts, ends):
            null_score = float(start[0] + end[0])
            positions = [index for index, sequence in enumerate(row.sequence_ids) if sequence == 1]
            if not positions:
                continue
            score, left, right = max(
                (float(start[i] + end[j]) - null_score, i, j)
                for i in positions for j in range(i, min(i + 28, positions[-1] + 1))
            )
            if score < ANSWER_MARGIN:
                continue
            first, last = row.offsets[left][0], row.offsets[right][1]
            answer = source["text"][first:last].strip()
            if answer:
                answers.append((score + source["relevance"], answer, source))
        return sorted(answers, key=lambda row: row[0], reverse=True)


def source_passages(item: Payload, pages: list[Payload], requested_page: int | None = None) -> Iterator[tuple[int | None, str, str]]:
    if requested_page is None:
        for text in chunks(item["note"]):
            yield None, text, "note"
    for page in pages:
        if requested_page is None or page["number"] == requested_page:
            for text in chunks(page["text"]):
                yield page["number"], text, "web" if page["number"] is None else "ocr"


def rank_passages(question: str, sources: list[Payload], words: Callable[[str], list[str]], semantic: SemanticSearch | None) -> list[Payload]:
    if not sources:
        return []
    topics = set(words(question)) - TOPIC_WORDS
    similarities = [0.0] * len(sources)
    if semantic is not None:
        query = semantic.query_vector(question)
        for start in range(0, len(sources), 16):
            batch = sources[start:start + 16]
            similarities[start:start + len(batch)] = (semantic.embed([
                row["title"] + ". " + row["text"] for row in batch
            ]) @ query).tolist()
    for source, similarity in zip(sources, similarities):
        vocabulary = set(words(source["title"] + " " + source["text"]))
        source["relevance"] = similarity * 2 + min(len(topics & vocabulary), 4) * 0.24 + source["priority"]
    return sorted(sources, key=lambda source: source["relevance"], reverse=True)[:8]


def cite(source):
    return {key: source[key] for key in ("item_id", "title", "kind", "page", "text", "origin")}


def answer_question(question: str, passages: list[Payload], reader: LibraryReader | None, show_page: bool = False, collection_scoped: bool = False) -> Payload:
    if not passages:
        location = "this collection" if collection_scoped else "your saved items"
        return {"answer": f"I couldn’t find an answer in {location}. Try naming an item or asking a more specific question.",
                "sources": [], "mode": "no_answer"}
    if show_page:
        # The user asked what a specific page says. Its OCR text is the answer.
        sources = [source for source in passages if source["item_id"] == passages[0]["item_id"]]
        return {"answer": sources[0]["text"], "sources": [cite(source) for source in sources[:3]], "mode": "excerpt"}
    if reader is None:
        return {"answer": "The answer model is unavailable. Here are saved excerpts related to your question.",
                "sources": [cite(source) for source in passages[:3]], "mode": "evidence"}
    results = reader.extract(question, passages)
    if not results:
        return {"answer": "I found related material, but it didn’t give me a clear answer.",
                "sources": [cite(source) for source in passages[:2]], "mode": "evidence"}
    _, answer, source = results[0]
    return {"answer": answer, "sources": [cite(source)], "mode": "answer"}
