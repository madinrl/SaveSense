"""Offline checks for repository documentation and gallery references."""

import re
import struct
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf8")


class DocumentationTests(unittest.TestCase):
    def test_workflow_badges_link_to_matching_workflows(self):
        workflows = {path.name for path in (ROOT / ".github/workflows").glob("*.yml")}
        badges = re.findall(
            r"/workflows/([\w.-]+\.yml)/badge\.svg[^)]*\)\]\([^)]*/workflows/([\w.-]+\.yml)", README
        )
        self.assertEqual({(name, name) for name in workflows}, set(badges))

    def test_gallery_matches_checklist_and_image_headers(self):
        gallery = set(re.findall(r"!\[[^\]]*\]\(docs/images/([\w-]+\.png)\)", README))
        folder = ROOT / "docs/images"
        checklist = (folder / "README.md").read_text(encoding="utf8")
        entries = re.findall(r"\]\(([\w-]+\.png)\) · (\d+) × (\d+)", checklist)
        self.assertTrue(gallery)
        self.assertEqual(gallery, {name for name, _, _ in entries})
        for name, width, height in entries:
            with self.subTest(name=name), (folder / name).open("rb") as image:
                header = image.read(24)
                self.assertEqual(header[:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(struct.unpack(">II", header[16:]), (int(width), int(height)))
