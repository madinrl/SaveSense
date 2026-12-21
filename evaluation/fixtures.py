"""Temporary SQLite fixtures. Attachment bytes are stubs, OCR text is labeled."""
import base64
import json
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

import server


@contextmanager
def library():
    with TemporaryDirectory() as folder:
        token = server.LIBRARY_ROOT.set(Path(folder))
        try:
            server.initialize(samples=False)
            with server.connect() as db:
                yield db
        finally:
            server.LIBRARY_ROOT.reset(token)


def insert(db, title, body):
    pages = []
    if isinstance(body, str):
        payload = dict(kind="note", note=body)
    elif isinstance(body, dict) and "web" in body:
        payload = dict(kind="link", url="https://example.org/article", page_text=body["web"])
    else:
        pdf = isinstance(body, list)
        pages = body if pdf else [body["image"]]
        prefix = b"%PDF-1.4" if pdf else b"\x89PNG\r\n\x1a\n"
        payload = dict(kind="pdf" if pdf else "screenshot", filename="sample.pdf" if pdf else "sample.png",
                       file=base64.b64encode(prefix).decode())
    item = server.create_item(db, dict(title=title, **payload))["id"]
    if pages:
        rows = [{"number": i, "text": text} for i, text in enumerate(pages, 1)]
        db.execute("INSERT INTO attachment_ocr(item_id,status,pages,total_pages) VALUES (?, 'ready', ?, ?)",
                   (item, json.dumps(rows), len(rows)))
    db.commit()
    return item
