import base64
import json
import os
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import ocr
import server
from evaluation.fixtures import library
from savesense.platform.ocr_models import DETECTOR


class EngineTests(unittest.TestCase):
    def test_engine_selection(self) -> None:
        with patch.dict(os.environ, SAVESENSE_OCR_ENGINE="auto"):
            for platform in ("darwin", "linux"):
                with patch.object(ocr.sys, "platform", platform):
                    self.assertIsInstance(ocr.select_engine(), ocr.RapidEngine)
            with patch.object(ocr.sys, "platform", "win32"):
                self.assertIsInstance(ocr.select_engine(), ocr.WindowsEngine)
                os.environ["SAVESENSE_OCR_ENGINE"] = "rapidocr"
                self.assertIsInstance(ocr.select_engine(), ocr.RapidEngine)

    def test_missing_and_invalid_assets_fail_before_inference(self) -> None:
        with TemporaryDirectory() as directory, patch.dict(os.environ, SAVESENSE_OCR_DIR=directory):
            with patch.object(ocr.subprocess, "run") as run:
                with self.assertRaisesRegex(RuntimeError, "setup_ocr"):
                    ocr.RapidEngine().scan(b"fixture", "image/png")
                (Path(directory) / DETECTOR).write_bytes(b"corrupt")
                with self.assertRaisesRegex(RuntimeError, "checksum"):
                    ocr.RapidEngine().scan(b"fixture", "image/png")
                run.assert_not_called()


@unittest.skipUnless(os.environ.get("SAVESENSE_REAL_OCR") == "1", "optional OCR dependencies required")
class RealOCR(unittest.TestCase):
    def test_generated_screenshot_and_scanned_pdf(self) -> None:
        from PIL import Image, ImageDraw, ImageFont

        hindi = "\u0928\u092e\u0938\u094d\u0924\u0947 \u092d\u093e\u0930\u0924"
        font = os.environ.get("SAVESENSE_TEST_FONT", "Lohit-Devanagari.ttf")
        images = []
        for text, face in [("SAVE RECEIPT", "DejaVuSans.ttf"), (hindi, font)]:
            image = Image.new("RGB", (740, 180), "white")
            ImageDraw.Draw(image).text((30, 32), text, font=ImageFont.truetype(face, 66), fill="black")
            images.append(image)
        screenshot, pdf = BytesIO(), BytesIO()
        images[0].save(screenshot, "PNG")
        images[0].save(pdf, "PDF", save_all=True, append_images=images[1:], quality=98)
        with library() as db, patch.dict(os.environ, SAVESENSE_OCR_ENGINE="rapidocr"):
            for kind, filename, stream in [
                ("screenshot", "fixture.png", screenshot),
                ("pdf", "fixture.pdf", pdf),
            ]:
                item = server.create_item(
                    db,
                    dict(
                        kind=kind,
                        title="Fixture",
                        filename=filename,
                        file=base64.b64encode(stream.getvalue()).decode(),
                    ),
                )["id"]
                db.commit()
                self.assertTrue(ocr.process_next(server.connect))
                result = db.execute("SELECT * FROM attachment_ocr WHERE item_id=?", (item,)).fetchone()
                self.assertEqual(result["status"], "ready", result["error"])
                pages = json.loads(result["pages"])
                self.assertIn("SAVE RECEIPT", " ".join(pages[0]["text"].upper().split()))
                if kind == "pdf":
                    self.assertEqual(result["total_pages"], 2)
                    self.assertEqual(pages[1]["number"], 2)
                    self.assertIn(hindi, " ".join(pages[1]["text"].split()))
                    hits = server.list_items(db, hindi)["items"]
                    self.assertEqual([(row["id"], row["ocr_match"]["page"]) for row in hits], [(item, 2)])
            self.assertEqual(len(server.list_items(db, "receipt")["items"]), 2)
