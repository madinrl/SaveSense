import json
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from build_cloud import build

STATIC = Path(__file__).resolve().parents[1] / "static"


class CloudBuildTests(unittest.TestCase):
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
            self.assertEqual(manifest["host_permissions"], [origin + "/*"])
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
