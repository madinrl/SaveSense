from __future__ import annotations

import json
import logging
import socket
import sqlite3
import ssl
import sys
import threading
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, ExitStack, contextmanager
from contextvars import ContextVar
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import BoundedSemaphore, Event, Thread
from time import perf_counter
from typing import Any
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener
from uuid import uuid4

from accounts import Accounts, session_token
from chat import (
    LibraryReader,
    chat_configured,
)
from library_backup import RestoreUploads
from notifications import run_reminder_alerts
from ocr import process_next
from safe_logging import create_logger, record, route_name
from savesense.ai.questions import ask_library as ask_library
from savesense.ai.questions import compare_collections as compare_collections
from savesense.ai.search import find_item as find_item
from savesense.ai.search import list_items as list_items
from savesense.ai.search import search_score as search_score
from savesense.ai.search import words as words
from savesense.core.clock import now as now
from savesense.core.fields import field as field
from savesense.core.items import approve_reminder as approve_reminder
from savesense.core.items import create_item as create_item
from savesense.core.items import edit_item as edit_item
from savesense.core.items import handle_deadline as handle_deadline
from savesense.core.items import list_deadlines as list_deadlines
from savesense.core.items import parse_attachment as parse_attachment
from savesense.core.items import review_collection as review_collection
from savesense.core.types import Payload
from savesense.platform.browser import open_browser
from savesense.storage.schema import initialize_schema
from semantic import MODEL_VERSION, SemanticSearch, configured, index_next

from . import backups, extension, reads, sessions, writes

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
LIBRARY_ROOT: ContextVar[Path | None] = ContextVar("library_root", default=None)
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/sign-in.js": ("sign-in.js", "text/javascript; charset=utf-8"),
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
    "/share-worker.js": ("share-worker.js", "text/javascript; charset=utf-8"),
    "/icon-192.png": ("icon-192.png", "image/png"),
    "/icon-512.png": ("icon-512.png", "image/png"),
    "/fonts/unbounded-vietnamese.woff2": ("fonts/unbounded-vietnamese.woff2", "font/woff2"),
    "/fonts/unbounded-latin-ext.woff2": ("fonts/unbounded-latin-ext.woff2", "font/woff2"),
    "/fonts/unbounded-latin.woff2": ("fonts/unbounded-latin.woff2", "font/woff2"),
    "/fonts/spacegrotesk-vietnamese.woff2": ("fonts/spacegrotesk-vietnamese.woff2", "font/woff2"),
    "/fonts/spacegrotesk-latin-ext.woff2": ("fonts/spacegrotesk-latin-ext.woff2", "font/woff2"),
    "/fonts/spacegrotesk-latin.woff2": ("fonts/spacegrotesk-latin.woff2", "font/woff2"),
}
for module in (ROOT / "static" / "js").glob("*.js"):
    ASSETS[f"/js/{module.name}"] = (f"js/{module.name}", "text/javascript; charset=utf-8")
DEFAULT_PORT = 8765
CAPTURE_ROUTE = "/api/capture/save"


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    db = sqlite3.connect(data_root() / "savesense.sqlite3")
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        with db:
            yield db
    finally:
        db.close()


def data_root() -> Path:
    return LIBRARY_ROOT.get() or DATA


def initialize(*, samples: bool = True) -> None:
    data_root().mkdir(parents=True, exist_ok=True)
    with connect() as db:
        initialize_schema(db, samples)


class Handler(BaseHTTPRequestHandler):
    server: LocalServer
    account: dict[str, str] | None
    status: int | None
    error_type: type[BaseException] | None

    def account_token(self) -> str | None:
        return session_token(self.headers.get("Cookie"))

    @contextmanager
    def request_library(self) -> Iterator[bool]:
        accounts = self.server.accounts
        user = accounts.user(self.account_token()) if accounts else None
        with ExitStack() as stack:
            if user and accounts and not stack.enter_context(accounts.using_library(user["id"])):
                user = None
            self.account = user
            token = LIBRARY_ROOT.set(accounts.library(user["id"]) if user and accounts else None)
            try:
                yield not accounts or bool(user)
            finally:
                LIBRARY_ROOT.reset(token)

    def sign_in_page(self) -> None:
        return self.send_content(
            200, (ROOT / "static" / "sign-in.html").read_bytes(), "text/html; charset=utf-8"
        )

    def handle_one_request(self) -> None:
        self.request_id = uuid4().hex
        self.path = ""
        self.status = self.error_type = None
        started = perf_counter()
        try:
            super().handle_one_request()
        except (OSError, sqlite3.Error, RuntimeError):
            self.close_connection = True
            if not self.status and getattr(self, "command", None):
                self.send_json(500, {"error": "SaveSense could not complete this request."})
        finally:
            error_type = sys.exc_info()[0] or self.error_type
            if self.status or error_type:
                record(
                    self.server.logger,
                    route_name(self.path),
                    self.status or 500,
                    started,
                    error_type,
                    self.request_id,
                )

    def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
        self.status = int(code)
        self.error_type = sys.exc_info()[0]

    def log_message(self, format: str, *args: Any) -> None:
        # BaseHTTPRequestHandler includes raw request lines in parser errors.
        self.error_type = sys.exc_info()[0]

    def is_local_host(self, host: str | None) -> bool:
        port = self.server.server_port
        return host in {f"127.0.0.1:{port}", f"localhost:{port}"}

    def send_headers(self, code: int, length: int, mime: str, headers: dict[str, str] | None = None) -> None:
        self.send_response(code)
        self.send_header("X-Request-ID", self.request_id)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(length))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'",
        )
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()

    def send_content(
        self, code: int, content: bytes, mime: str, headers: dict[str, str] | None = None
    ) -> None:
        self.send_headers(code, len(content), mime, headers)
        self.wfile.write(content)

    def send_json(self, code: int, data: object, headers: dict[str, str] | None = None) -> None:
        self.send_content(code, json.dumps(data).encode("utf-8"), "application/json; charset=utf-8", headers)

    def do_GET(self) -> None:
        if not self.is_local_host(self.headers.get("Host")):
            return self.send_json(HTTPStatus.FORBIDDEN, {"error": "Open SaveSense on localhost."})
        path = urlsplit(self.path).path
        with self.request_library() as allowed:
            if path == "/api/account/session":
                return self.send_json(
                    200,
                    {
                        "beta": bool(self.server.accounts),
                        "username": self.account["name"] if self.account else None,
                    },
                )
            if not allowed and path in {"/", "/sign-in"}:
                return self.sign_in_page()
            if path == "/sign-in":
                return self.send_content(303, b"", "text/plain", {"Location": "/"})
            if not allowed and path not in ASSETS and path != "/api/health":
                return self.send_json(401, {"error": "Sign in to your SaveSense library."})
            return reads.read_request(self)

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        if self.server.accounts and path in {
            "/api/account/register",
            "/api/account/login",
            "/api/account/logout",
            "/api/account/password",
            "/api/account/delete",
        }:
            return sessions.account_write(self, path)
        with self.request_library() as allowed:
            if path == CAPTURE_ROUTE:
                return extension.extension_post(self, allowed)
            if not allowed:
                return self.send_json(401, {"error": "Sign in to your SaveSense library."})
            if path == "/api/backup/preview":
                return backups.preview_backup(self)
            writes.mutate(self)

    def do_DELETE(self) -> None:
        with self.request_library() as allowed:
            if not allowed:
                return self.send_json(401, {"error": "Sign in to your SaveSense library."})
            writes.mutate(self)

    def do_OPTIONS(self) -> None:
        extension.do_OPTIONS(self)

    def valid_local_write(self) -> bool:
        host = self.headers.get("Host")
        scheme = "https" if isinstance(self.connection, ssl.SSLSocket) else "http"
        return self.is_local_host(host) and self.headers.get("Origin") == f"{scheme}://{host}"

    def restore_uploads(self) -> RestoreUploads:
        return self.server.uploads_for(self.account["id"] if self.account else None)


class LocalServer(ThreadingHTTPServer):
    workers: dict[str, BackgroundWorker]
    restore_uploads: dict[str | None, RestoreUploads]
    semantic: SemanticSearch | None = None
    semantic_loading = False
    library_reader: LibraryReader | None = None
    logger: logging.Logger
    allow_reuse_address = False

    def __init__(
        self, address: tuple[str, int], handler: type[Handler], accounts: Accounts | None = None
    ) -> None:
        self.accounts = accounts
        self.workers = {}
        self.models = {"semantic": "not_configured", "reader": "not_configured"}
        self.restore_uploads = {}
        # Serialize session issuance with credential changes and revocation.
        self.auth_slots = BoundedSemaphore(1)
        super().__init__(address, handler)
        self.logger = create_logger(DATA / "logs", self.server_port)

    def handle_error(self, request: socket.socket | tuple[bytes, socket.socket], client_address: Any) -> None:
        # handle_one_request already recorded the class. The default socket
        # handler prints the traceback and client address to stderr.
        pass

    def start_worker(self, name: str, target: Callable[..., None], *args: Any) -> None:
        if name in self.models:
            self.models[name] = "loading"
        thread = BackgroundWorker(self, name, target, args)
        self.workers[name] = thread
        thread.start()

    def diagnostics(self) -> Payload:
        workers = {}
        for name in ("ocr", "reminders", "semantic", "reader"):
            thread = self.workers.get(name)
            if not thread:
                workers[name] = "disabled"
            elif thread.failed:
                workers[name] = "failed"
            elif thread.is_alive():
                workers[name] = "running"
            else:
                workers[name] = "finished" if name == "reader" else "stopped"
        return {
            "versions": {
                "python": ".".join(map(str, sys.version_info[:3])),
                "sqlite": sqlite3.sqlite_version,
                "semantic_index": MODEL_VERSION,
            },
            "models": self.models.copy(),
            "workers": workers,
        }

    def uploads_for(self, owner: str | None) -> RestoreUploads:
        return self.restore_uploads.setdefault(owner, RestoreUploads())

    def close_uploads(self, owner: str | None) -> None:
        # Windows cannot delete a library with an open restore preview.
        uploads = self.restore_uploads.pop(owner, None)
        if uploads:
            uploads.close()

    def server_close(self) -> None:
        for uploads in self.restore_uploads.values():
            uploads.close()
        super().server_close()
        if hasattr(self, "logger"):
            for handler in self.logger.handlers[:]:
                self.logger.removeHandler(handler)
                handler.close()

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class BackgroundWorker(Thread):
    def __init__(
        self, server: LocalServer, name: str, target: Callable[..., None], args: tuple[Any, ...]
    ) -> None:
        super().__init__(name=name, target=target, args=args, daemon=True)
        self.server = server
        self.failed = False

    def run(self) -> None:
        started = perf_counter()
        try:
            super().run()
        except (ImportError, OSError, RuntimeError, ValueError, TypeError, KeyError, sqlite3.Error):
            self.fail(started, sys.exc_info()[0])
        finally:
            # Native bindings can also raise their own exception classes.
            if not self.failed and sys.exc_info()[0]:
                self.fail(started, sys.exc_info()[0])

    def fail(self, started: float, error_type: type[BaseException] | None) -> None:
        self.failed = True
        if self.name in self.server.models:
            self.server.models[self.name] = "failed"
        if self.name == "semantic":
            self.server.semantic_loading = False
            self.server.semantic = None
        record(self.server.logger, "worker/" + self.name, 500, started, error_type)


def start_server(beta: bool = False, *, container: bool = False) -> None:
    accounts = Accounts(DATA / "beta") if beta else None
    if not beta:
        initialize()
    port = 8767 if beta else DEFAULT_PORT
    try:
        # Docker forwards the host's loopback port to the container interface.
        server = LocalServer(("0.0.0.0" if container else "127.0.0.1", port), Handler, accounts)
    except OSError as exc:
        if container or beta or exc.errno not in {48, 98, 10013, 10048}:
            raise
        server = LocalServer(("127.0.0.1", 0), Handler)
    with server:
        url = f"http://127.0.0.1:{server.server_port}/"
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        stop_workers = Event()
        try:
            opener = build_opener(ProxyHandler({}))
            try:
                with opener.open(url + "api/health", timeout=4) as response:
                    ready = json.load(response) == {"app": "SaveSense", "ready": True}
            except (OSError, URLError, ValueError):
                ready = False
            if not ready:
                raise RuntimeError(
                    f"The browser address {url} did not respond to the local connection check."
                )
            print(f"SaveSense is ready at {url}", flush=True)
            print("Keep this window open while using SaveSense.", flush=True)
            server.start_worker("ocr", run_ocr_worker, stop_workers, accounts)
            if not container and not beta and sys.platform in {"win32", "darwin", "linux"}:
                server.start_worker(
                    "reminders", run_reminder_alerts, connect, server.server_port, stop_workers
                )
            if configured():
                server.semantic_loading = True
                server.start_worker("semantic", run_semantic_worker, server, stop_workers)
            if chat_configured():
                server.start_worker("reader", load_library_reader, server)
            if "--open" in sys.argv:
                open_browser(url)
            worker.join()
        except KeyboardInterrupt:
            pass
        finally:
            stop_workers.set()
            server.shutdown()


def worker_pass(
    process: Callable[[Callable[[], AbstractContextManager[sqlite3.Connection]]], bool],
    accounts: Accounts | None,
) -> bool:
    if not accounts:
        return process(connect)
    worked = False
    for path in accounts.library_paths():
        with accounts.using_library(path.name) as available:
            if available:
                token = LIBRARY_ROOT.set(path)
                try:
                    worked |= process(connect)
                finally:
                    LIBRARY_ROOT.reset(token)
    return worked


def run_ocr_worker(stop: Event, accounts: Accounts | None = None) -> None:
    while not stop.is_set():
        try:
            worked = worker_pass(process_next, accounts)
        except sqlite3.Error:
            worked = False
        if not worked:
            stop.wait(1)


def run_semantic_worker(server: LocalServer, stop: Event) -> None:
    engine = SemanticSearch()
    server.semantic = engine
    server.semantic_loading = False
    server.models["semantic"] = "ready"
    while not stop.is_set():
        try:
            worked = worker_pass(lambda db: index_next(db, engine), server.accounts)
        except sqlite3.Error:
            worked = False
        if not worked:
            stop.wait(1)


def load_library_reader(server: LocalServer) -> None:
    server.library_reader = LibraryReader()
    server.models["reader"] = "ready"


def main() -> None:
    original_hook = threading.excepthook

    # Native tokenizers and ONNX can raise extension-specific exceptions.
    # Never print their potentially sensitive messages in a thread traceback.
    def worker_error(args: threading.ExceptHookArgs) -> None:
        if not isinstance(args.thread, BackgroundWorker):
            original_hook(args)

    threading.excepthook = worker_error
    try:
        start_server(beta="--beta" in sys.argv, container="--container" in sys.argv)
    except (OSError, RuntimeError, sqlite3.Error) as error:
        print(f"SaveSense could not start: {type(error).__name__}", file=sys.stderr)
        sys.exit(1)
