import json
import re
import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

from build_cloud import build
from build_vercel import package

STATIC = Path(__file__).resolve().parents[1] / "static"


class CloudBuildTests(unittest.TestCase):
    def test_vercel_output_is_website_only_with_project_csp(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            origin = "https://fixture.supabase.co"
            package(origin, "sb_publishable_TEST", "https://site.example", root)
            config = json.loads((root / "config.json").read_text())
            self.assertEqual(config["version"], 3)
            frame, app = config["routes"][:2]
            headers = app["headers"]
            self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
            self.assertIn("script-src 'none'", frame["headers"]["Content-Security-Policy"])
            self.assertIsNone(re.fullmatch(app["src"], "/extension-frame/"))
            self.assertTrue(re.fullmatch(app["src"], "/"))
            self.assertEqual(headers["Referrer-Policy"], "no-referrer")
            self.assertIn("connect-src 'self' " + origin, headers["Content-Security-Policy"])
            site = root / "static"
            for asset in ("index.html", "access.js", "privacy.html", "terms.html"):
                self.assertTrue((site / asset).is_file())
            self.assertFalse(any(site.rglob("*.zip")))
            self.assertFalse((site / "extension-worker.js").exists())

    def test_store_archive_has_manifest_at_root_and_no_website(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            build("https://example.supabase.co", "sb_publishable_TEST", "https://site.example", root)
            with zipfile.ZipFile(root / "savesense-cloud.zip") as archive:
                self.assertIsNone(archive.testzip())
                manifest = json.loads(archive.read("manifest.json"))
                self.assertEqual(manifest["manifest_version"], 3)
                self.assertIn(manifest["background"]["service_worker"], archive.namelist())
                self.assertNotIn("website.js", archive.namelist())
                self.assertNotIn("account.html", archive.namelist())
                self.assertNotIn("extension-account.js", archive.namelist())
                self.assertIn("offscreen", manifest["permissions"])
                self.assertNotIn("externally_connectable", manifest)
                self.assertNotIn("cookies", manifest["permissions"])
                self.assertNotIn("tabs", manifest["permissions"])

    def test_site_and_extension_include_their_local_modules(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            origin = "https://example.supabase.co"
            build(origin, "sb_publishable_TEST", "https://site.example", root)
            site = root / "website"
            extension = root / "chrome-extension"
            self.assertTrue((site / "workspace.js").is_file())
            assets = {path.relative_to(STATIC) for path in (STATIC / "js").rglob("*.js")}
            for name in ("landing", "state", "api", "render", "chat", "reminders", "dialogs", "settings"):
                self.assertIn(Path("js", name + ".js"), assets)
            for path in assets:
                self.assertEqual((STATIC / path).read_bytes(), (site / path).read_bytes())
            self.assertIn("connect-src 'self' " + origin, (site / "_headers").read_text())
            manifest = json.loads((extension / "manifest.json").read_text(encoding="utf8"))
            self.assertEqual(manifest["host_permissions"], ["https://site.example/*"])
            self.assertTrue((site / "extension-frame/index.html").is_file())
            self.assertEqual(manifest["content_scripts"][0]["matches"], ["https://site.example/extension-frame/"])
            for bundle in (site, extension, STATIC):
                for module in bundle.rglob("*.js"):
                    imports = re.findall(
                        r"""(?:from\s+|import\s*\(?\s*)['"](\.{1,2}/[^'"]+)['"]""",
                        module.read_text(encoding="utf8"),
                    )
                    for path in imports:
                        with self.subTest(module=module, path=path):
                            target = (module.parent / path).resolve()
                            self.assertTrue(target.is_relative_to(bundle.resolve()))
                            self.assertTrue(target.is_file())

    def test_capture_permission_cannot_be_widened_by_site_input(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for invalid in ("https://*.example.org", "https://site.example:99999", "https://site.example/path"):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    build("https://fixture.supabase.co", "sb_publishable_TEST", invalid, root)
            build("https://fixture.supabase.co", "sb_publishable_TEST", "http://127.0.0.1:8849/", root)
            ext = root / "chrome-extension"
            manifest = json.loads((ext / "manifest.json").read_text())
            self.assertEqual(manifest["host_permissions"], ["http://127.0.0.1/*"])
            self.assertIn("http://127.0.0.1:8849/", (ext / "capture-session.js").read_text(encoding="utf8"))
