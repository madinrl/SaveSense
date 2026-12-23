"""Package the static Supabase website and its code-free Chrome extension."""
import argparse
import json
import re
import shutil
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent


def build(project_url: str, publishable_key: str, website_url: str, output: Path) -> None:
    project_url = project_url.rstrip("/")
    if not re.fullmatch(r"https://[a-z0-9-]+\.supabase\.co", project_url):
        raise ValueError("Use the HTTPS Project URL from your Supabase dashboard.")
    if not re.fullmatch(r"sb_publishable_[a-zA-Z0-9_-]+", publishable_key):
        raise ValueError("Use the Supabase publishable key. Secret keys are never packaged.")
    site = urlsplit(website_url)
    local_preview = site.scheme == "http" and site.hostname in {"localhost", "127.0.0.1"}
    if (not site.hostname or (site.scheme != "https" and not local_preview)
            or site.username or site.password or site.query or site.fragment or site.path not in {"", "/"}):
        raise ValueError("Use a website origin such as https://your-site.example or http://127.0.0.1:8000.")
    config = {"supabaseUrl": project_url, "publishableKey": publishable_key,
              "websiteUrl": website_url.rstrip("/") + "/"}

    source = ROOT / "cloud"
    original = ROOT / "chrome-extension"
    assets = ROOT / "static"
    website, extension = output / "website", output / "chrome-extension"
    if website.exists() or extension.exists():
        raise ValueError("Choose a new output folder so an older build is not overwritten.")
    for target in (website, extension):
        target.mkdir(parents=True)
        (target / "config.js").write_text("export const config = " + json.dumps(config) + ";\n", encoding="utf-8")
        shutil.copyfile(source / "supabase-client.js", target / "supabase-client.js")
        shutil.copyfile(assets / "styles.css", target / "styles.css")
        shutil.copytree(assets / "fonts", target / "fonts")
    for name in ("index.html", "website.js", "workspace.js", "access.js", "cloud.css", "icons.js",
                 "privacy.html", "terms.html"):
        shutil.copyfile(source / name, website / name)
    shutil.copytree(assets / "js", website / "js")
    origin = project_url
    (website / "_headers").write_text(
        "/*\n"
        "  X-Content-Type-Options: nosniff\n"
        "  Referrer-Policy: no-referrer\n"
        "  Content-Security-Policy: default-src 'self'; object-src 'none'; base-uri 'none'; "
        f"frame-ancestors 'none'; form-action 'self'; connect-src 'self' {origin}\n",
        encoding="utf-8",
    )
    for name in ("extension-worker.js", "extension-session.js", "extension-account.js"):
        shutil.copyfile(source / name, extension / name)
    shutil.copyfile(source / "extension-account.html", extension / "account.html")
    shutil.copyfile(original / "page-capture.js", extension / "page-capture.js")
    shutil.copytree(original / "icons", extension / "icons")
    manifest = json.loads((original / "manifest.json").read_text(encoding="utf-8"))
    manifest["name"] = "Save to SaveSense Cloud"
    manifest["version"] = "1.5.0"
    manifest["homepage_url"] = config["websiteUrl"]
    manifest["description"] = "Save the current page to your private SaveSense cloud library in one click."
    manifest["background"] = {"service_worker": "extension-worker.js", "type": "module"}
    manifest["host_permissions"] = [origin + "/*"]
    manifest["content_security_policy"] = {
        "extension_pages": f"script-src 'self'; object-src 'self'; connect-src {origin}",
    }
    manifest["action"]["default_title"] = "Save to SaveSense Cloud"
    (extension / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    shutil.make_archive(str(output / "savesense-cloud"), "zip", extension)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-url", required=True)
    parser.add_argument("--publishable-key", required=True)
    parser.add_argument("--website-url", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        build(args.project_url, args.publishable_key, args.website_url, args.output)
    except (OSError, ValueError) as error:
        parser.exit(1, f"SaveSense cloud build failed: {error}\n")
    print(f"Website and Chrome extension built in {args.output}")
