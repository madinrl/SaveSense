"""Validation shared by saves, edits, and backup restore."""
from __future__ import annotations

from urllib.parse import urlsplit

MAX_FILE = 8 * 1024 * 1024
KINDS = {"link", "note", "screenshot", "pdf"}


def check_url(url: str) -> str:
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or any(c.isspace() for c in url):
        raise ValueError("Enter a valid URL starting with https:// or http://.")
    return url


def attachment_mime(kind: str, prefix: bytes) -> str:
    if kind == "pdf" and prefix.startswith(b"%PDF-"):
        return "application/pdf"
    if kind == "screenshot":
        if prefix.startswith(b"\x89PNG\r\n\x1a\n"):
            return "image/png"
        if prefix.startswith(b"\xff\xd8\xff"):
            return "image/jpeg"
        if prefix[:4] == b"RIFF" and prefix[8:12] == b"WEBP":
            return "image/webp"
    return ""
