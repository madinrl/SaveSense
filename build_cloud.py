"""Package the static Supabase website and its code-free Chrome extension."""
import argparse
import json
import re
import shutil
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent


def website_headers(origin: str) -> dict[str, str]:
    return {
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": (
            "default-src 'self'; object-src 'none'; base-uri 'none'; "
            f"form-action 'self'; connect-src 'self' {origin}"
        ),
    }


def build(project_url: str, publishable_key: str, website_url: str, output: Path) -> None:
    project_url = project_url.rstrip("/")
    if not re.fullmatch(r"https://[a-z0-9-]+\.supabase\.co", project_url):
        raise ValueError("Use the HTTPS Project URL from your Supabase dashboard.")
    if not re.fullmatch(r"sb_publishable_[a-zA-Z0-9_-]+", publishable_key):
        raise ValueError("Use the Supabase publishable key. Secret keys are never packaged.")
    site = urlsplit(website_url)
    local_preview = site.scheme == "http" and site.hostname in {"localhost", "127.0.0.1"}
    if (not site.hostname or not re.fullmatch(r"[a-zA-Z0-9.-]+(?::[0-9]{1,5})?", site.netloc)
            or site.port == 0 or (site.scheme != "https" and not local_preview)
            or site.username or site.password or site.query or site.fragment or site.path not in {"", "/"}):
        raise ValueError("Use a website origin such as https://your-site.example or http://127.0.0.1:8000.")
    web_origin = f"{site.scheme}://{site.hostname}"
    if site.port and site.port != (443 if site.scheme == "https" else 80):
        web_origin += f":{site.port}"
    config = {"supabaseUrl": project_url, "publishableKey": publishable_key, "websiteUrl": web_origin + "/"}

    source = ROOT / "cloud"
    original = ROOT / "chrome-extension"
    assets = ROOT / "static"
    website, extension = output / "website", output / "chrome-extension"
    if website.exists() or extension.exists():
        raise ValueError("Choose a new output folder so an older build is not overwritten.")
    for target in (website, extension):
        target.mkdir(parents=True)
        (target / "config.js").write_text("export const config = " + json.dumps(config) + ";\n", encoding="utf-8")
    shutil.copyfile(assets / "styles.css", website / "styles.css")
    shutil.copytree(assets / "fonts", website / "fonts")
    for name in ("index.html", "website.js", "workspace.js", "access.js", "cloud.css", "icons.js",
                 "privacy.html", "terms.html", "supabase-client.js"):
        shutil.copyfile(source / name, website / name)
    (website / "extension-frame").mkdir()
    shutil.copyfile(source / "extension-frame.html", website / "extension-frame/index.html")
    shutil.copytree(assets / "js", website / "js")
    (website / "_headers").write_text(
        "/*\n"
        + "".join(f"  {name}: {value}\n" for name, value in website_headers(project_url).items())
        + "".join(f"{path}\n  Content-Security-Policy: frame-ancestors 'none'\n"
                  for path in ("/", "/index", "/index.html", "/terms", "/terms.html", "/privacy", "/privacy.html"))
        + "/extension-frame/*\n  Content-Security-Policy: frame-ancestors chrome-extension:; script-src 'none'\n",
        encoding="utf-8",
    )
    for name in ("extension-worker.js", "offscreen.html", "offscreen.js"):
        shutil.copyfile(source / name, extension / name)
    # Static isolated-world scripts are classic JS. Package the same client locally.
    client = (source / "supabase-client.js").read_text(encoding="utf8").replace("export class ", "class ")
    capture = (source / "capture-session.js").read_text(encoding="utf8")
    (extension / "capture-session.js").write_text(
        f"const config = {json.dumps(config)};\n{client}\n{capture}", encoding="utf8"
    )
    shutil.copyfile(original / "page-capture.js", extension / "page-capture.js")
    shutil.copytree(original / "icons", extension / "icons")
    manifest = json.loads((original / "manifest.json").read_text(encoding="utf-8"))
    manifest["name"] = "Save to SaveSense Cloud"
    manifest["version"] = "1.6.0"
    manifest["minimum_chrome_version"] = "116"
    manifest["homepage_url"] = config["websiteUrl"]
    manifest["description"] = "Save the current page to your private SaveSense cloud library in one click."
    manifest["background"] = {"service_worker": "extension-worker.js", "type": "module"}
    pattern = f"{site.scheme}://{site.hostname}/"
    manifest["host_permissions"] = [pattern + "*"]
    manifest["permissions"].append("offscreen")
    manifest["content_scripts"] = [{
        "matches": [pattern + "extension-frame/"], "all_frames": True,
        "js": ["capture-session.js"], "run_at": "document_start",
    }]
    manifest["content_security_policy"] = {
        "extension_pages": f"script-src 'self'; object-src 'none'; connect-src 'none'; frame-src {web_origin}",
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
