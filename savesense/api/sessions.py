from __future__ import annotations

import json
import sqlite3
import ssl
from typing import TYPE_CHECKING

from savesense.core.types import Payload

from . import server as runtime

if TYPE_CHECKING:
    from .server import Handler


def account_write(self: Handler, path: str) -> None:
    if not self.valid_local_write():
        return self.send_json(403, {"error": "Use the SaveSense sign-in page."})
    try:
        size = int(self.headers.get("Content-Length", "0"))
        if not 0 < size <= 4096 or self.headers.get_content_type() != "application/json":
            raise ValueError("Invalid sign-in request.")
        payload = json.loads(self.rfile.read(size))
        if not isinstance(payload, dict):
            raise ValueError("Invalid sign-in request.")
        with self.server.auth_slots:
            status, result, headers = update_account(self, path, payload)
        return self.send_json(status, result, headers)
    except (ValueError, UnicodeError) as error:
        return self.send_json(400, {"error": str(error)})
    except (OSError, sqlite3.Error):
        return self.send_json(500, {"error": "SaveSense could not open this account."})


def update_account(self: Handler, path: str, payload: Payload) -> tuple[int, Payload, dict[str, str]]:
    accounts = self.server.accounts
    assert accounts is not None
    previous = self.account_token()
    secure = isinstance(self.connection, ssl.SSLSocket)
    denied: tuple[int, Payload, dict[str, str]] = (
        401,
        {"error": "Sign-in failed. Check your details or try again later."},
        {},
    )
    ip = self.client_address[0]
    if path in {"/api/account/password", "/api/account/delete"}:
        user = accounts.user(previous)
        if not user or accounts.login(user["name"], payload.get("current_password"), ip) != user:
            return denied
        if path.endswith("/password"):
            accounts.change_password(user, payload.get("new_password"), payload.get("confirmation"))
        else:
            accounts.delete_account(
                user["id"], payload.get("confirmation"), before_remove=self.server.close_uploads
            )
    elif path != "/api/account/logout":
        name, password = payload.get("username"), payload.get("password")
        user = (
            accounts.register(name, password)
            if path.endswith("/register")
            else accounts.login(name, password, ip)
        )
        if not user:
            return denied
        token = runtime.LIBRARY_ROOT.set(accounts.library(user["id"]))
        try:
            runtime.initialize(samples=False)
        finally:
            runtime.LIBRARY_ROOT.reset(token)
        cookie = accounts.start_session(user["id"], previous, secure=secure)
        return 200, {"username": user["name"]}, {"Set-Cookie": cookie}
    cookie = accounts.end_session(previous, secure=secure)
    return 200, {"ok": True}, {"Set-Cookie": cookie}
