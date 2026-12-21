"""Local beta accounts and browser sessions, separate from library databases."""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import shutil
import sqlite3
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from http.cookies import CookieError, SimpleCookie
from pathlib import Path
from threading import Lock
from time import time
from uuid import uuid4

COOKIE = "savesense_beta"
SESSION_AGE = 7 * 24 * 60 * 60
# First delayed attempt, then threshold for a full lockout.
LOGIN_LIMITS = {"name": (3, 8), "ip": (12, 20)}
FAILURE_WINDOW = 30 * 60
LOCKOUT = 15 * 60
BACKOFF_BASE = 2
MAX_DELAY = 120
USERNAME = re.compile(r"[a-z0-9][a-z0-9_.-]{2,39}")
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")


class Accounts:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.guard = Lock()
        self.active = Counter()
        root.mkdir(parents=True, exist_ok=True)
        self.path = root / "accounts.sqlite3"
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE,
                    salt BLOB NOT NULL, password_hash BLOB NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
                    expires REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS login_failures (
                    scope TEXT, identifier TEXT, failures INTEGER NOT NULL,
                    last_failure REAL NOT NULL, blocked_until REAL NOT NULL,
                    PRIMARY KEY(scope, identifier)
                );
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def register(self, name: object, password: object) -> dict[str, str]:
        name, password = credentials(name, password)
        salt = secrets.token_bytes(16)
        user = {"id": uuid4().hex, "name": name}
        password_hash = hash_password(password, salt)
        try:
            with self.connect() as db:
                db.execute("INSERT INTO users VALUES (?, ?, ?, ?)", (user["id"], name, salt, password_hash))
        except sqlite3.IntegrityError as error:
            raise ValueError("Could not create this account.") from error
        return user

    def login(self, name: object, password: object, ip: str = "local") -> dict[str, str] | None:
        name = name.strip().lower() if isinstance(name, str) else ""
        valid = isinstance(password, str) and 12 <= len(password) <= 128
        keys = (("name", name), ("ip", ip))
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            now = time()
            db.execute("DELETE FROM login_failures WHERE last_failure <= ?", (now - FAILURE_WINDOW,))
            counts = {}
            for key in keys:
                attempt = db.execute(
                    "SELECT * FROM login_failures WHERE scope=? AND identifier=?", key
                ).fetchone()
                if attempt and attempt["blocked_until"] > now:
                    return None
                counts[key] = attempt["failures"] if attempt and attempt["failures"] < LOGIN_LIMITS[key[0]][1] else 0
            row = db.execute("SELECT * FROM users WHERE name = ?", (name,)).fetchone()
            candidate = hash_password(password if valid else "", row["salt"] if row else bytes(16))
            matches = hmac.compare_digest(row["password_hash"] if row else bytes(len(candidate)), candidate)
            if matches and valid and row:
                db.execute("DELETE FROM login_failures WHERE scope='name' AND identifier=?", (name,))
                return {"id": row["id"], "name": row["name"]}
            for key, count in counts.items():
                start, limit = LOGIN_LIMITS[key[0]]
                count += 1
                delay = 0
                if count >= limit:
                    delay = LOCKOUT
                elif count >= start:
                    delay = min(MAX_DELAY, BACKOFF_BASE ** (count - start + 1))
                db.execute("INSERT OR REPLACE INTO login_failures VALUES (?, ?, ?, ?, ?)",
                           (*key, count, now, now + delay))
        return None

    @contextmanager
    def using_library(self, user_id: str) -> Iterator[bool]:
        # Admit concurrent reads and workers, but never reopen a deleted library.
        with self.guard, self.connect() as db:
            exists = bool(db.execute("SELECT 1 FROM users WHERE id=?", (user_id,)).fetchone())
            if exists:
                self.active[user_id] += 1
        try:
            yield exists
        finally:
            if exists:
                with self.guard:
                    self.active[user_id] -= 1
                    if not self.active[user_id]:
                        del self.active[user_id]

    def change_password(self, user: dict[str, str], password: object, confirmation: object) -> None:
        if password != confirmation:
            raise ValueError("The new passwords must match.")
        credentials(user["name"], password)
        salt = secrets.token_bytes(16)
        hashed = hash_password(password, salt)
        with self.connect() as db:
            db.execute("UPDATE users SET salt=?, password_hash=? WHERE id=?", (salt, hashed, user["id"]))
            db.execute("DELETE FROM sessions WHERE user_id=?", (user["id"],))

    def delete_account(self, user_id: str, confirmation: object, *, before_remove: Callable[[str], None] | None = None) -> None:
        if confirmation != "DELETE" or not re.fullmatch("[a-f0-9]{32}", user_id):
            raise ValueError("Type DELETE to confirm account deletion.")
        with self.guard, self.connect() as db:
            if self.active[user_id]:
                raise ValueError("Library in use. Try again after processing finishes.")
            if before_remove:
                before_remove(user_id)
            db.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
            if db.execute("DELETE FROM users WHERE id=?", (user_id,)).rowcount:
                path = self.library(user_id)
                if path.exists():
                    shutil.rmtree(path)

    def start_session(self, user_id: str, previous: str | None = None, *, secure: bool = False) -> str:
        token = secrets.token_urlsafe(32)
        with self.connect() as db:
            db.execute("DELETE FROM sessions WHERE expires <= ? OR token_hash = ?", (time(), digest(previous)))
            db.execute("INSERT INTO sessions VALUES (?, ?, ?)", (digest(token), user_id, time() + SESSION_AGE))
        return cookie_header(token, SESSION_AGE, secure=secure)

    def end_session(self, token: str | None, *, secure: bool = False) -> str:
        with self.connect() as db:
            db.execute("DELETE FROM sessions WHERE token_hash = ?", (digest(token),))
        return cookie_header("", 0, secure=secure)

    def user(self, token: str | None) -> dict[str, str] | None:
        if not token:
            return None
        with self.connect() as db:
            row = db.execute("""
                SELECT users.id, users.name FROM sessions JOIN users ON users.id = sessions.user_id
                WHERE token_hash = ? AND expires > ?
            """, (digest(token), time())).fetchone()
        return dict(row) if row else None

    def library(self, user_id: str) -> Path:
        return self.root / "libraries" / user_id

    def library_paths(self) -> list[Path]:
        libraries = self.root / "libraries"
        return [db.parent for db in libraries.glob("*/savesense.sqlite3")]


def credentials(name, password):
    name = name.strip().lower() if isinstance(name, str) else ""
    if not USERNAME.fullmatch(name):
        raise ValueError("Choose a username of 3 to 40 letters, numbers, dots, dashes or underscores.")
    if not isinstance(password, str) or not 12 <= len(password) <= 128:
        raise ValueError("Use a password of 12 to 128 characters.")
    return name, password


def hash_password(password, salt):
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**15, r=8, p=1, maxmem=64 * 1024 * 1024)


def digest(token):
    return hashlib.sha256(token.encode("ascii")).hexdigest() if token else ""


def session_token(header: str | None) -> str | None:
    try:
        cookie = SimpleCookie(header or "").get(COOKIE)
    except CookieError:
        return None
    return cookie.value if cookie and TOKEN.fullmatch(cookie.value) else None


def cookie_header(token, age, *, secure=False):
    flag = "; Secure" if secure or os.getenv("SAVESENSE_SECURE_COOKIES") == "1" else ""
    return f"{COOKIE}={token}; Path=/; Max-Age={age}; HttpOnly; SameSite=Lax{flag}"
