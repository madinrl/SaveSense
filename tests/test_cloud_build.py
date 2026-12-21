import json
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from build_cloud import build


class CloudBuildTests(unittest.TestCase):
    def test_site_and_extension_include_their_local_modules(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            origin = "https://example.supabase.co"
            build(origin, "sb_publishable_TEST", "https://site.example", root)
            site = root / "website"
            extension = root / "chrome-extension"
            self.assertTrue((site / "workspace.js").is_file())
            self.assertIn("connect-src 'self' " + origin, (site / "_headers").read_text())
            manifest = json.loads((extension / "manifest.json").read_text(encoding="utf8"))
            self.assertEqual(manifest["host_permissions"], [origin + "/*"])
            for bundle in (site, extension):
                for module in bundle.glob("*.js"):
                    imports = re.findall(r"""from ['"](\./[^'"]+)['"]""", module.read_text(encoding="utf8"))
                    for path in imports:
                        with self.subTest(module=module.name, path=path):
                            self.assertTrue((bundle / path).is_file())
