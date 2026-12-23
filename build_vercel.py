"""Generate Vercel Build Output v3 with project-specific headers and only website assets."""
import json
import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from build_cloud import build, website_headers


def package(project: str, key: str, site: str, output: Path) -> None:
    if not site.startswith("https://"):
        raise ValueError("The beta site requires an HTTPS origin.")
    with TemporaryDirectory() as temp:
        root = Path(temp)
        build(project, key, site, root)
        website = root / "website"
        headers = website_headers(project.rstrip("/"))
        headers["Cache-Control"] = "no-cache"
        headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        policy = "Content-Security-Policy"
        frame = {**headers, policy: headers[policy] + "; frame-ancestors chrome-extension:; script-src 'none'"}
        headers[policy] += "; frame-ancestors 'none'"
        routes = [
            {"src": "/extension-frame/$", "headers": frame, "continue": True},
            {"src": "/(?!extension-frame/$).*", "headers": headers, "continue": True},
            {"handle": "filesystem"},
        ]
        shutil.copytree(website, output / "static", ignore=shutil.ignore_patterns("_headers"))
        (output / "config.json").write_text(json.dumps({"version": 3, "routes": routes}), encoding="utf8")


if __name__ == "__main__":
    package(os.environ["SAVESENSE_SUPABASE_URL"], os.environ["SAVESENSE_SUPABASE_PUBLISHABLE_KEY"],
            os.environ["SAVESENSE_SITE_URL"], Path(".vercel/output"))
