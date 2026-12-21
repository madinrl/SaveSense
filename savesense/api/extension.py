from __future__ import annotations

import json
import sqlite3
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from capture import capture_link, valid_origin
from savesense.core.items import (
    create_item,
)

from . import server as runtime

if TYPE_CHECKING:
    from .server import Handler


def extension_headers(self: Handler) -> dict[str, str] | None:
    origin = self.headers.get("Origin")
    if self.is_local_host(self.headers.get("Host")) and origin and valid_origin(origin):
        return {
            "Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Credentials": "true",
            "Vary": "Origin",
        }
    return None


def do_OPTIONS(self: Handler) -> None:
    headers = extension_headers(self)
    requested = self.headers.get("Access-Control-Request-Headers", "")
    if (
        not headers
        or urlsplit(self.path).path != runtime.CAPTURE_ROUTE
        or any(
            h.strip().lower() not in {"content-type", "x-savesense-capture"}
            for h in requested.split(",")
            if h.strip()
        )
        or self.headers.get("Access-Control-Request-Method") != "POST"
    ):
        return self.send_json(403, {"error": "This request is not allowed."})
    self.send_content(
        204,
        b"",
        "application/json",
        {
            **headers,
            "Access-Control-Allow-Methods": "POST",
            "Access-Control-Allow-Headers": "Content-Type, X-SaveSense-Capture",
            "Access-Control-Allow-Private-Network": "true",
        },
    )


def extension_post(self: Handler, allowed: bool) -> None:
    headers = extension_headers(self)
    if not headers or self.headers.get("X-SaveSense-Capture") != "1":
        return self.send_json(403, {"error": "Open the Save to SaveSense Chrome extension."})
    if not allowed:
        return self.send_json(401, {"error": "Sign in to SaveSense before saving."}, headers)
    try:
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= 450_000:
            return self.send_json(413, {"error": "The save request is too large."}, headers)
        if self.headers.get_content_type() != "application/json":
            return self.send_json(415, {"error": "Expected JSON."}, headers)
        payload = json.loads(self.rfile.read(length))
        if not isinstance(payload, dict):
            raise ValueError("Invalid request.")
        with runtime.connect() as db:
            result = capture_link(db, payload, create_item)
        self.send_json(201, result, headers)
    except (UnicodeError, json.JSONDecodeError):
        self.send_json(400, {"error": "The request could not be read."}, headers)
    except ValueError as exc:
        self.send_json(400, {"error": str(exc)}, headers)
    except sqlite3.Error:
        self.send_json(500, {"error": "SaveSense could not update its local library."}, headers)
