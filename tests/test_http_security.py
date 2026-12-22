"""Exercise the real loopback handler using only disposable private libraries."""
import base64
import json
import os
import sqlite3
import unittest
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile
from threading import Event, Thread
from time import monotonic, sleep
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import accounts
import server
from evaluation.fixtures import insert


PASSWORD = "temporary test password"
EXTENSION = "chrome-extension://" + "a" * 32
CAPTURE = {"Origin": EXTENSION, "X-SaveSense-Capture": "1"}


class HttpSecurity(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        data = patch.object(server, "DATA", root)
        data.start()
        self.addCleanup(data.stop)
        self.users = accounts.Accounts(root / "beta")
        self.http = server.LocalServer(("127.0.0.1", 0), server.Handler, self.users)
        self.addCleanup(self.http.server_close)
        thread = Thread(target=self.http.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.http.shutdown)
        self.origin = f"http://127.0.0.1:{self.http.server_port}"

    def request(self, method, path, status=200, cookie="", payload=None, **headers):
        client = HTTPConnection(*self.http.server_address, timeout=10)
        body = json.dumps(payload or {}) if method == "POST" else None
        try:
            client.request(method, "/api/" + path, body, {
                "Origin": self.origin, "Cookie": cookie, "Content-Type": "application/json", **headers,
            })
            response = client.getresponse()
            self.headers = response.headers
            data = response.read()
            self.assertEqual(response.status, status, (method, path, data[:200]))
            return json.loads(data) if data and response.headers.get_content_type() == "application/json" else data
        finally:
            client.close()

    def session(self, name="alex", action="register", password=PASSWORD):
        self.request("POST", "account/" + action, 200, "", {"username": name, "password": password})
        cookie = self.headers["Set-Cookie"]
        for flag in ("HttpOnly", "SameSite=Lax", "Path=/"):
            self.assertIn(flag, cookie)
        return cookie.split(";")[0]

    def test_import_confirm_requires_current_preview_and_same_user(self):
        a, b = self.session("alex"), self.session("casey")
        payload = {"format": "pocket", "text": "url\nhttps://private.example"}
        self.request("POST", "import/preview", 401, "", payload)
        self.request("POST", "import/preview", 403, a, payload, Origin="https://other.example")
        preview = self.request("POST", "import/preview", 200, a, payload)
        payload.update(preview=preview["preview"])
        self.request("POST", "import/confirm", 409, a, payload)
        payload.update(confirm=True)
        self.request("POST", "import/confirm", 409, b, payload)
        self.request("POST", "import/confirm", 409, a, dict(payload, text="url\nhttps://changed.example"))
        self.assertEqual(self.request("POST", "import/confirm", 200, a, payload)["imported"], 1)
        self.request("POST", "import/confirm", 409, a, payload)
        self.assertEqual(self.request("POST", "import/preview", 200, b, payload)["counts"]["new"], 1)

    def log_rows(self, minimum):
        deadline = monotonic() + 3
        handler = self.http.logger.handlers[0]
        while True:
            handler.acquire()
            try:
                rows = [json.loads(line) for path in (server.DATA / "logs").glob("*.log*")
                        for line in path.read_text(encoding="utf-8").splitlines()]
            finally:
                handler.release()
            if len(rows) >= minimum:
                return rows
            if monotonic() >= deadline:
                self.fail("Missing HTTP log entries")
            sleep(0.01)

    def test_private_log_schema_and_rotation(self):
        cookie = self.session("privateuser")
        uid = self.users.user(accounts.session_token(cookie))["id"]
        payload = dict(kind="link", title="SecretTitle", url="https://secret.example/",
                       note="SecretNote", page_text="SecretBody")
        saved = self.request("POST", "items", 201, cookie, payload)
        with closing(sqlite3.connect(self.users.library(uid) / "savesense.sqlite3")) as db:
            pdf = insert(db, "PrivatePDF", ["HiddenOCRAnswer"])
        reply = self.request("POST", "chat", 200, cookie, {"item_id": pdf, "question": "What does page 1 say?"})
        self.assertEqual(reply["answer"], "HiddenOCRAnswer")
        self.request("GET", "items/" + saved["id"] + "?q=PrivateQuery", 200, cookie)
        request_id = self.headers["X-Request-ID"]
        self.request("GET", "SecretPath", 404, cookie)
        with patch.object(server, "list_items", side_effect=sqlite3.OperationalError("SecretDatabaseMessage")):
            self.request("GET", "items", 500, cookie)
        self.log_rows(6)
        self.http.logger.handlers[0].maxBytes = 1
        self.request("GET", "items?q=AnotherQuery", 200, cookie)
        rows = self.log_rows(7)
        self.assertEqual(len(list((server.DATA / "logs").glob("*.log*"))), 2)
        for row in rows:
            self.assertEqual(set(row), {"request_id", "route", "duration_ms", "status", "error_class"})
            self.assertRegex(row["request_id"], r"^[a-f0-9]{32}$")
            self.assertGreaterEqual(row["duration_ms"], 0)
        by_id = {row["request_id"]: row for row in rows}
        self.assertEqual(by_id[request_id]["route"], "/api/items/:id")
        self.assertIn((500, "OperationalError"), [(r["status"], r["error_class"]) for r in rows])
        for secret in [*payload.values(), "PrivatePDF", "HiddenOCRAnswer", "PrivateQuery", "AnotherQuery",
                       "SecretPath", "SecretDatabaseMessage", PASSWORD, "privateuser", cookie, uid, pdf, saved["id"]]:
            self.assertNotIn(secret, json.dumps(rows))

    def test_diagnostics_and_worker_failures(self):
        self.assertEqual(self.request("GET", "health"), {"app": "SaveSense", "ready": True})
        self.request("GET", "diagnostics", 401)
        cookie = self.session("privateuser")
        stop = Event()
        self.addCleanup(stop.set)
        self.http.start_worker("ocr", stop.wait)
        with patch.object(server, "SemanticSearch", side_effect=ImportError("PrivateModelPath")), \
                patch.object(server, "LibraryReader", side_effect=RuntimeError("PrivateAnswer")):
            self.http.start_worker("semantic", server.run_semantic_worker, self.http, stop)
            self.http.start_worker("reader", server.load_library_reader, self.http)
            for name in ("semantic", "reader"):
                self.http.workers[name].join(3)
        result = self.request("GET", "diagnostics", 200, cookie)
        self.assertEqual(result["models"], {"semantic": "failed", "reader": "failed"})
        self.assertEqual(result["workers"], {"ocr": "running", "reminders": "disabled",
                                             "semantic": "failed", "reader": "failed"})
        self.assertEqual(set(result["versions"]), {"python", "sqlite", "semantic_index"})
        rows = self.log_rows(6)
        self.assertEqual({row["error_class"] for row in rows if row["status"] == 500},
                         {"ImportError", "RuntimeError"})
        for secret in ("PrivateModelPath", "PrivateAnswer", "privateuser", cookie, str(server.DATA)):
            self.assertNotIn(secret, json.dumps([rows, result]))
        with patch.object(server, "LibraryReader", return_value=object()):
            self.http.start_worker("reader", server.load_library_reader, self.http)
            self.http.workers["reader"].join(3)
        result = self.request("GET", "diagnostics", 200, cookie)
        self.assertEqual(result["models"]["reader"], "ready")
        self.assertEqual(result["workers"]["reader"], "finished")

    def test_session_host_origin_and_body_limits(self):
        for method, path in [("GET", "items"), ("GET", "tasks"), ("GET", "reminders"),
                             ("POST", "items"), ("DELETE", "items/" + "0" * 32),
                             ("POST", "account/delete"), ("POST", "account/password")]:
            self.request(method, path, 401)
        cookie = self.session()
        self.request("GET", "items", 403, cookie, Host="example.org")
        for headers in ({"Host": "example.org"}, {"Origin": "https://example.org"}, {"Origin": "null"}):
            for path in ("items", "account/logout"):
                self.request("POST", path, 403, cookie, **headers)
        for path, size, mime_error, size_error in [
            ("account/login", 4096, 400, 400), ("items", 12 * 1024 * 1024, 415, 413),
            ("capture/save", 450000, 415, 413),
        ]:
            params = CAPTURE if path == "capture/save" else {}
            self.request("POST", path, mime_error, cookie, **{**params, "Content-Type": "text/plain"})
            self.request("POST", path, size_error, cookie, **{**params, "Content-Length": str(size + 1)})

    def test_extension_cors(self):
        path = "capture/save"
        preflight = {"Origin": EXTENSION, "Access-Control-Request-Method": "POST",
                     "Access-Control-Request-Headers": "content-type,x-savesense-capture"}
        self.request("OPTIONS", path, 204, **preflight)
        self.assertEqual(self.headers["Access-Control-Allow-Origin"], EXTENSION)
        self.assertEqual(self.headers["Access-Control-Allow-Methods"], "POST")
        self.assertEqual(self.headers["Access-Control-Allow-Headers"], "Content-Type, X-SaveSense-Capture")
        self.assertEqual(self.headers["Access-Control-Allow-Private-Network"], "true")
        self.request("OPTIONS", "items", 403, **preflight)
        for bad in ({"Origin": EXTENSION + "x"}, {"Host": "example.org"},
                    {"Access-Control-Request-Method": "DELETE"}, {"Access-Control-Request-Headers": "authorization"}):
            self.request("OPTIONS", path, 403, **{**preflight, **bad})
            self.assertNotIn("Access-Control-Allow-Origin", self.headers)
        self.request("POST", path, 401, **CAPTURE)
        self.assertEqual(self.headers["Access-Control-Allow-Credentials"], "true")
        cookie = self.session()
        self.request("POST", path, 403, cookie, Origin=EXTENSION)
        self.request("POST", path, 403, cookie, **{"X-SaveSense-Capture": "1"})
        page = {"request_id": str(uuid4()), "title": "Test", "url": "https://example.org/"}
        saved = self.request("POST", path, 201, cookie, page, **CAPTURE)
        self.assertEqual(self.headers["Access-Control-Allow-Origin"], EXTENSION)
        self.request("GET", "items/" + saved["id"], 200, cookie)

    def test_private_resources_are_isolated(self):
        alice, bob = self.session("alice"), self.session("bob")
        pdf = b"%PDF-1.4 private content"
        payload = {"title": "Private", "kind": "pdf", "filename": "private.pdf",
                   "file": base64.b64encode(pdf).decode()}
        item = self.request("POST", "items", 201, bob, payload)["id"]
        path = "items/" + item
        task = {"task": {"title": "Read", "steps": [], "done": False}}
        self.request("POST", path + "/task", 200, bob, task)
        draft = {"item_id": item, "title": "Review", "due": "2099-01-01T12:00:00+00:00"}
        reminder = "reminders/" + self.request("POST", "reminders", 201, bob, draft)["id"]
        self.request("GET", reminder + "/calendar", 200, bob)
        for route in (path, path + "/file", path + "/ocr", reminder + "/calendar"):
            self.request("GET", route, 404, alice)
        self.assertEqual(self.request("GET", "items", 200, alice)["items"], [])
        for route in ("tasks", "reminders"):
            self.assertEqual(self.request("GET", route, 200, alice), [])
        self.request("POST", path + "/task", 404, alice, {"task": None})
        self.request("POST", path + "/edit", 404, alice, {**payload, "title": "Changed", "file": "JVBERi0="})
        self.request("POST", reminder + "/complete", 404, alice)
        self.request("POST", "reminders", 400, alice, draft)
        self.request("DELETE", path, 404, alice)
        self.assertEqual(self.request("GET", path, 200, bob)["title"], "Private")
        self.assertEqual(self.request("GET", path + "/file", 200, bob), pdf)
        self.assertEqual(self.request("GET", "tasks", 200, bob)[0]["task"], task["task"])
        self.assertIsNone(self.request("GET", "reminders", 200, bob)[0]["completed"])

    def test_login_failure_responses_and_peer_address(self):
        self.session()
        errors = []
        for name in ("missing", "alex", "alex", "alex", "alex"):
            errors.append(self.request("POST", "account/login", 401, "",
                                       {"username": name, "password": "wrong password"},
                                       **{"X-Forwarded-For": "192.0.2.10"}))
        self.assertEqual(errors, [errors[0]] * len(errors))
        with self.users.connect() as db:
            row = db.execute("SELECT identifier FROM login_failures WHERE scope='ip'").fetchone()
            self.assertEqual(row[0], "127.0.0.1")

    def test_password_change_and_deletion(self):
        with patch.dict(os.environ, SAVESENSE_SECURE_COOKIES="1"):
            first = self.session()
            self.assertIn("; Secure", self.headers["Set-Cookie"])
        second = self.session("alex", "login")
        uid = self.users.user(accounts.session_token(first))["id"]
        library = self.users.library(uid)
        new = "replacement test password"
        change = {"current_password": PASSWORD, "new_password": new, "confirmation": new}
        self.request("POST", "account/password", 400, first, {**change, "confirmation": "wrong"})
        self.request("POST", "account/password", 401, first, {**change, "current_password": new})
        self.request("POST", "account/password", 200, first, change)
        self.assertIn("Max-Age=0", self.headers["Set-Cookie"])
        for cookie in (first, second):
            self.request("GET", "items", 401, cookie)
        self.request("POST", "account/login", 401, "", {"username": "alex", "password": PASSWORD})
        first, second = [self.session("alex", "login", new) for _ in range(2)]
        other = self.session("jules")
        delete = {"current_password": new, "confirmation": "DELETE"}
        self.request("POST", "account/delete", 401, first, {**delete, "current_password": PASSWORD})
        self.request("POST", "account/delete", 400, first, {"current_password": new})
        self.assertTrue(library.is_dir())
        preview = TemporaryFile(dir=library)
        self.addCleanup(preview.close)
        self.http.uploads_for(uid).stage(SimpleNamespace(file=preview))
        self.request("POST", "account/delete", 200, first, delete)
        self.assertTrue(preview.closed)
        self.assertFalse(library.exists())
        for cookie in (first, second):
            self.request("GET", "items", 401, cookie)
        self.request("GET", "items", 200, other)
        self.request("POST", "account/login", 401, "", {"username": "alex", "password": new})
