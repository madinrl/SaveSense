import io
import sqlite3
import unittest

import library_backup
import server
from evaluation.fixtures import library
from savesense.core.imports import MAX_BYTES, import_links, parse_export


class ImportTests(unittest.TestCase):
    def test_browser_preview_folders_and_backup(self):
        payload = dict(
            format="bookmarks",
            text="""<DL><DT><H3>Outer</H3><DL><DT><H3>A &amp; B</H3>
        <DL><DT><A HREF="https://EXAMPLE.org:443" TAGS="x,y">Fish &amp; Chips</A></DL>
        <DT><A href="https://example.org/#anchor">Copy</A>
        <DT><A href="https://example.org/?q=1">Other</A></DL></DL>""",
        )
        with library() as db:
            _, result = import_links(db, payload, "local", False)
            self.assertEqual(result["counts"], dict(new=2, duplicate=1, invalid=0))
            self.assertEqual(db.total_changes, 0)
            payload.update(confirm=True, preview=result["preview"])
            with db:
                _, done = import_links(db, payload, "local", True)
            self.assertEqual(done["collections_created"], 2)
            archive = io.BytesIO()
            library_backup.write_backup(db, archive)
            archive.seek(0)
            library_backup.restore_backup(db, server.data_root(), library_backup.read_backup(archive))
            rows = db.execute(
                "SELECT title,name,source FROM items JOIN collection_items ci ON items.id=ci.item_id JOIN collections c ON c.id=ci.collection_id ORDER BY title"
            )
            self.assertEqual(
                [tuple(row) for row in rows],
                [("Fish & Chips", "A & B", "import"), ("Other", "Outer", "import")],
            )
            self.assertEqual(import_links(db, payload, "local", False)[1]["counts"]["duplicate"], 3)

    def test_csv_metadata_and_invalid_rows(self):
        with library() as db:
            payload = dict(
                format="raindrop",
                text='\ufeffTitle,URL,tags,folder,note,excerpt\r\n"猫, <img>",https://a.test,"art,books",Sites,"a\nb",c\r\nbad,row',
            )
            _, result = import_links(db, payload, "local", False)
            row, bad = result["entries"]
            self.assertEqual(
                (row["title"], row["tags"], row["folder"], row["note"]),
                ("猫, <img>", ["art", "books"], "Sites", "a\nb\n\nc"),
            )
            self.assertEqual(bad["status"], "invalid")
            payload = dict(
                format="pocket",
                text="url,tags\nhttps://a.test,a|b\njavascript:alert(1),\nhttps://user:pass@a.test,\nhttps://a.test:abc,\n",
            )
            _, result = import_links(db, payload, "local", False)
            self.assertEqual(result["entries"][0]["tags"], ["a", "b"])
            self.assertEqual(result["counts"]["invalid"], 3)

    def test_invalid_exports(self):
        for kind, text in [
            ("other", "url"),
            ("bookmarks", ""),
            ("pocket", "title\nX"),
            ("pocket", 'url\n"oops'),
            ("raindrop", "url,url"),
            ("bookmarks", "a" * (MAX_BYTES + 1)),
            ("pocket", "url\n" + "x\n" * 10001),
        ]:
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                parse_export(kind, text)

    def test_batch_rolls_back_on_write_failure(self):
        with library() as db:
            db.execute("""CREATE TEMP TRIGGER fail BEFORE INSERT ON items
                        WHEN NEW.title='fail' BEGIN SELECT RAISE(ABORT,'test'); END""")
            payload = dict(
                format="raindrop", text="title,url,folder\none,https://a.test,F\nfail,https://b.test,F"
            )
            payload.update(confirm=True, preview=import_links(db, payload, "local", False)[1]["preview"])
            with self.assertRaises(sqlite3.IntegrityError), db:
                import_links(db, payload, "local", True)
            for table in ["items", "collections", "collection_items"]:
                self.assertEqual(db.execute("SELECT count(*) FROM " + table).fetchone()[0], 0)
