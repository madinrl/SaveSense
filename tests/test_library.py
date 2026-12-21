import io
import json
import unittest
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import accounts
import capture
import library_backup as backup
import library_collections as groups
import library_workflows as workflows
import server
from evaluation.fixtures import insert, library


class LibraryTests(unittest.TestCase):
    def setUp(self):
        scope = library()
        self.db = scope.__enter__()
        self.addCleanup(scope.__exit__, None, None, None)

    def test_empty_library(self):
        self.assertEqual(server.list_items(self.db, "")["items"], [])
        self.assertNotEqual(server.data_root(), server.DATA)

    def test_capture_retries_and_url_edit(self):
        save = dict(title="Field notes", url="https://example.org/", page_text="Typography",
                    request_id=str(uuid4()))
        first = capture.capture_link(self.db, save, server.create_item)
        self.db.commit()
        self.assertEqual(first, capture.capture_link(self.db, save, server.create_item))
        self.db.commit()
        hits = server.list_items(self.db, "Typography")["items"]
        self.assertEqual(len(hits), 1)
        self.assertIn("Typography", hits[0]["page_match"]["text"])
        server.edit_item(self.db, first["id"], dict(title="New", url="https://example.org/new"))
        self.assertFalse(server.list_items(self.db, "Typography")["items"])

    def test_reject_invalid_attachments(self):
        for data in ("%%%", "YWJj"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                server.parse_attachment("pdf", dict(filename="notes.pdf", file=data))

    def test_page_search_and_excerpt(self):
        item = insert(self.db, "Program", ["Welcome", "Room Pelican"])
        hit = server.list_items(self.db, "Pelican")["items"][0]
        self.assertEqual(hit["ocr_match"]["page"], 2)
        reply = server.ask_library(self.db, dict(item_id=item, question="What does page 2 say?"), None, None)
        self.assertEqual(reply["answer"], "Room Pelican")
        self.assertEqual(reply["sources"][0]["page"], 2)
        self.assertEqual(reply["sources"][0]["item_id"], item)

    def test_compare_keeps_sources_separate(self):
        ids = [insert(self.db, "Workshop", "Workshop starts at " + t) for t in ("noon", "midnight")]
        left, right = [groups.create_collection(self.db, name, item)["id"]
                       for name, item in zip(("Day", "Night"), ids)]
        pair = server.compare_collections(self.db, dict(question="When does the workshop start?",
                                          left_collection_id=left, right_collection_id=right), None, None)
        for key, item in zip(("left", "right"), ids):
            self.assertEqual([s["item_id"] for s in pair[key]["sources"]], [item])
        with self.assertRaises(ValueError):
            server.ask_library(self.db, dict(question="Workshop?", item_id=ids[0], collection_id=right), None, None)

    def test_deadline_requires_approval_and_retry_is_safe(self):
        item = insert(self.db, "Portfolio", ["Overview", "Submit by 18 December 2030 at 5 PM."])
        suggestion, = server.list_deadlines(self.db)
        self.assertEqual(suggestion["page"], 2)
        self.assertIsNone(self.db.execute("SELECT id FROM reminders").fetchone())
        due = datetime.now(timezone.utc) + timedelta(days=1)
        results = []
        for _ in range(2):
            with self.db:
                results.append(server.handle_deadline(self.db, item, suggestion["id"],
                                                       dict(title="Edited", due=due.isoformat())))
        self.assertEqual(results[0], results[1])
        self.assertEqual([r[0] for r in self.db.execute("SELECT title FROM reminders")], ["Edited"])
        self.assertFalse(server.list_deadlines(self.db))

    def test_dismiss_does_not_schedule(self):
        item = insert(self.db, "Form", "Applications close on December 18, 2030.")
        suggestion, = server.list_deadlines(self.db)
        server.handle_deadline(self.db, item, suggestion["id"])
        self.assertFalse(server.list_deadlines(self.db))
        self.assertIsNone(self.db.execute("SELECT id FROM reminders").fetchone())

    def test_backup_restores_tasks_tags_and_ocr(self):
        item = insert(self.db, "Map", ["Harbor", "Station"])
        task = workflows.clean_task(dict(title="Visit", done=False, steps=[dict(text="Pack", done=True)]))
        tags = workflows.clean_tags(["Trip", "trip"])
        self.db.execute("UPDATE items SET tags=?, task=?", (json.dumps(tags), json.dumps(task)))
        self.db.commit()
        archive = io.BytesIO()
        backup.write_backup(self.db, archive)
        plan = backup.read_backup(archive)
        server.edit_item(self.db, item, dict(title="Changed"))
        self.db.commit()
        backup.restore_backup(self.db, server.data_root(), plan)
        hit, = server.list_items(self.db, "Station")["items"]
        self.assertEqual((hit["title"], hit["tags"], hit["task"]), ("Map", ["Trip"], task))
        self.assertEqual(hit["ocr_match"]["page"], 2)
        self.assertEqual(len(list((server.data_root() / "backups").glob("*.zip"))), 1)

    def test_invalid_zip(self):
        with self.assertRaises(ValueError):
            backup.read_backup(io.BytesIO(b"invalid backup"))

    def test_beta_session_and_isolation(self):
        users = accounts.Accounts(server.data_root() / "accounts")
        first, second = [users.register(name, "local test password") for name in ("alex", "jules")]
        self.assertNotEqual(users.library(first["id"]), users.library(second["id"]))
        token = accounts.session_token(users.start_session(first["id"]))
        self.assertEqual(users.user(token)["id"], first["id"])
        users.end_session(token)
        self.assertIsNone(users.user(token))
