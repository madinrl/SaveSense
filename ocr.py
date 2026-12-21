import base64
import json
import os
import subprocess
import sys
from collections.abc import Callable
from contextlib import AbstractContextManager
from pathlib import Path
from sqlite3 import Connection
from time import time
from typing import Protocol, TypedDict

from savesense.platform.ocr_models import model_dir, verify

SCRIPT = Path(__file__).with_name("ocr_windows.ps1")
LEASE_SECONDS = 140


class Page(TypedDict):
    number: int
    text: str


class OcrEngine(Protocol):
    def scan(self, file: bytes, mime: str) -> tuple[list[Page], int]: ...


class RapidEngine:
    def scan(self, file: bytes, mime: str) -> tuple[list[Page], int]:
        try:
            verify(model_dir())
        except OSError as exc:
            raise RuntimeError("Install requirements-ocr.txt and run python setup_ocr.py, then retry.") from exc
        try:
            result = subprocess.run(
                [sys.executable, "-m", "savesense.platform.rapid_worker", mime],
                cwd=SCRIPT.parent, input=file, capture_output=True, timeout=110,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("Text recognition timed out. Try a smaller attachment.") from exc
        if result.returncode:
            raise RuntimeError("RapidOCR could not read this file. Check the OCR installation and attachment.")
        output = json.loads(result.stdout)
        return output["pages"], output["total"]


class WindowsEngine:
    def scan(self, file: bytes, mime: str) -> tuple[list[Page], int]:
        return windows_scan(file, mime)


def select_engine() -> OcrEngine:
    if sys.platform == "win32" and os.getenv("SAVESENSE_OCR_ENGINE") != "rapidocr":
        return WindowsEngine()
    return RapidEngine()


def scan(file: bytes, mime: str) -> tuple[list[Page], int]:
    return select_engine().scan(file, mime)


def windows_scan(file: bytes, mime: str) -> tuple[list[Page], int]:
    if os.name != "nt":
        raise RuntimeError("Attachment OCR requires Windows.")
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    # Pass only the fixed script as code. Attachment bytes go through stdin.
    command = base64.b64encode(SCRIPT.read_text(encoding="utf-8").encode("utf-16-le")).decode("ascii")
    try:
        result = subprocess.run(
            [str(powershell), "-NoProfile", "-NonInteractive", "-EncodedCommand", command],
            input=base64.b64encode(file), capture_output=True, timeout=100,
            env={**os.environ, "SAVESENSE_OCR_MIME": mime},
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Text recognition timed out.") from exc
    if result.returncode:
        raise RuntimeError("Windows could not read this attachment. Check that the file opens and is not password protected.")
    output = json.loads(result.stdout.decode("utf-8-sig"))
    if "error" in output:
        raise RuntimeError(output["error"])
    pages: list[Page] = [{"number": page["number"], "text": page["text"][:20000]} for page in output["pages"]]
    return pages, output["total"]


def process_next(connect: Callable[[], AbstractContextManager[Connection]]) -> bool:
    current = time()
    lease = current + LEASE_SECONDS
    with connect() as db:
        item = db.execute("""
            SELECT items.id
            FROM items LEFT JOIN attachment_ocr ON attachment_ocr.item_id = items.id
            WHERE items.file IS NOT NULL AND
                (attachment_ocr.item_id IS NULL OR (status = 'pending' AND lease_until < ?))
            ORDER BY items.created LIMIT 1
        """, (current,)).fetchone()
        if not item:
            return False
        claimed = db.execute("""
            INSERT INTO attachment_ocr (item_id, status, lease_until)
            SELECT id, 'pending', ? FROM items WHERE id = ? AND file IS NOT NULL
            ON CONFLICT(item_id) DO UPDATE SET lease_until = excluded.lease_until
            WHERE status = 'pending' AND lease_until < ?
        """, (lease, item["id"], current)).rowcount
        if not claimed:
            return True
        item = db.execute("SELECT id, file, mime FROM items WHERE id = ?", (item["id"],)).fetchone()

    pages, total, error = [], 0, ""
    try:
        pages, total = scan(item["file"], item["mime"])
    except RuntimeError as exc:
        error = str(exc)
    except (OSError, ValueError, KeyError, TypeError):
        error = "Text recognition could not finish. You can try again."
    status = "failed" if error else "ready"
    with connect() as db:
        db.execute("""
            UPDATE attachment_ocr SET status = ?, pages = ?, total_pages = ?, error = ?, lease_until = 0
            WHERE item_id = ? AND lease_until = ?
        """, (status, json.dumps(pages), total, error, item["id"], lease))
    return True
