"""Optional Chromium integration check. Uses a disposable profile and synthetic Supabase responses."""

import json
from contextlib import ExitStack
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import sync_playwright

from build_cloud import build
from build_vercel import package

PROJECT = "https://fixture.supabase.co"


def main() -> None:
    with ExitStack() as stack:
        root = Path(stack.enter_context(TemporaryDirectory()))
        site = root / "output/static"

        saves, refreshes, errors = [], [], []

        class MockAPI(SimpleHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def reply(self, data):
                self.send_response(200)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header(
                    "Access-Control-Allow-Headers", "apikey, authorization, content-type, prefer"
                )
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(data).encode())

            def do_OPTIONS(self):
                self.reply({})

            def do_GET(self):
                if self.path.startswith("/rest/v1/saves?"):
                    token = self.headers.get("Authorization")
                    self.reply([row for row in saves if token == "Bearer fixture-" + row["owner_id"]])
                else:
                    self.reply([])

            def do_POST(self):
                item = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                if self.path.startswith("/auth/v1/token"):
                    if "refresh_token" in self.path:
                        who = item["refresh_token"]
                        refreshes.append(who)
                    else:
                        who = item["email"].split("@")[0]
                    self.reply(
                        dict(
                            user=dict(id=who, email=who + "@example.org"),
                            access_token="fixture-" + who,
                            refresh_token=who,
                            expires_in=3600,
                        )
                    )
                elif self.path == "/rest/v1/saves":
                    assert self.headers["Authorization"] == "Bearer fixture-" + item["owner_id"]
                    item.update(created_at="2026-01-01T00:00:00Z", tags=[], favorite=False)
                    saves.append(item)
                    self.reply([item])
                else:
                    self.reply({})

        api = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), MockAPI))
        Thread(target=api.serve_forever, daemon=True).start()
        stack.callback(api.shutdown)
        endpoint = f"http://127.0.0.1:{api.server_port}"

        class Handler(SimpleHTTPRequestHandler):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=str(site), **kwargs)

            def log_message(self, *args):
                pass

            def end_headers(self):
                for key, value in routes[0 if self.path == "/extension-frame/" else 1]["headers"].items():
                    self.send_header(key, value)
                super().end_headers()

        http = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), Handler))
        url = f"http://127.0.0.1:{http.server_port}/"
        package(PROJECT, "sb_publishable_TEST", "https://site.example", root / "output")
        routes = json.loads((root / "output/config.json").read_text().replace(PROJECT, endpoint))["routes"]
        build(PROJECT, "sb_publishable_TEST", url, root)
        (site / "config.js").write_bytes((root / "website/config.js").read_bytes())
        Thread(target=http.serve_forever, daemon=True).start()
        stack.callback(http.shutdown)

        # Simulate the toolbar event and its temporary activeTab grant only in this test copy.
        extension = root / "chrome-extension"
        for path in (site / "config.js", extension / "config.js", extension / "capture-session.js"):
            path.write_text(path.read_text(encoding="utf8").replace(PROJECT, endpoint), encoding="utf8")
        manifest = json.loads((extension / "manifest.json").read_text())
        manifest["host_permissions"].append("http://localhost/*")
        (extension / "manifest.json").write_text(json.dumps(manifest))
        with (extension / "extension-worker.js").open("a", encoding="utf8") as worker:
            worker.write("""
globalThis.testClick = async () => {
  const [tab] = await chrome.tabs.query({url: 'http://localhost/*'});
  await capture(tab);
  return chrome.action.getTitle({tabId: tab.id});
};
let paused;
globalThis.beginSave = async () => {
  paused = await openFrame();
  return ask(paused, {type: 'ready'});
};
globalThis.endSave = async () => {
  try {
    return await ask(paused, {type: 'save', item: {id: 'stale', url: 'http://localhost/test'}});
  } finally {
    await closeFrame();
  }
};
""")
        pw = stack.enter_context(sync_playwright())
        browser = pw.chromium.launch_persistent_context(
            str(root / "profile"),
            channel="chromium",
            headless=True,
            args=[f"--disable-extensions-except={extension}", f"--load-extension={extension}"],
        )
        stack.callback(browser.close)
        browser.set_default_timeout(8000)
        sw = (
            browser.service_workers[0] if browser.service_workers else browser.wait_for_event("serviceworker")
        )
        browser.on("pageerror", lambda exc: errors.append(str(exc)))

        browser.route(
            "http://localhost/**",
            lambda r: r.fulfill(
                content_type="text/html", body="<title>Test page</title><main>Workshop notes</main>"
            ),
        )
        page = browser.new_page()
        page.goto("http://localhost/test")

        def click():
            status = sw.evaluate("testClick()")
            print(status, flush=True)
            return status

        def login(tab, who):
            tab.fill("#credentials [name=email]", who + "@example.org")
            tab.fill("#credentials [name=password]", "fictional")
            tab.click("#auth-submit")
            tab.wait_for_selector("#library")
            tab.wait_for_load_state("networkidle")

        with browser.expect_page() as opened:
            assert "Sign in" in click()
        library = opened.value
        login(library, "alpha")
        assert not saves
        assert "Saved to" in click()
        assert saves[0]["page_text"] == "Workshop notes"
        assert saves[0]["url"] == "http://localhost/test"
        library.reload()
        library.wait_for_selector("#saves .item-card")
        assert "Test page" in library.inner_text("#saves")
        library.evaluate(
            """key => {
            const s = JSON.parse(localStorage.getItem(key));
            s.expires = 0;
            localStorage.setItem(key, JSON.stringify(s));
        }""",
            "savesense-account:" + endpoint,
        )
        library.close()
        assert "Saved to" in click()
        assert refreshes == ["alpha"]
        library = browser.new_page()
        library.goto(url + "?view=library")
        library.click("#sign-out")
        library.wait_for_load_state("networkidle")
        with browser.expect_page() as signed_out:
            assert "Sign in" in click()
        assert len(saves) == 2
        signed_out.value.close()
        login(library, "beta")
        assert "Test page" not in library.inner_text("#saves")
        assert "Saved to" in click()
        assert sw.evaluate("beginSave()") == "ready"
        library.click("#sign-out")
        library.wait_for_load_state("networkidle")
        login(library, "alpha")
        assert sw.evaluate("endSave()") == "changed"
        assert [row["owner_id"] for row in saves] == ["alpha", "alpha", "beta"]
        assert not sw.evaluate("chrome.runtime.getContexts({contextTypes:['OFFSCREEN_DOCUMENT']})")
        assert not sw.evaluate("chrome.storage.local.get(null)")
        assert not errors, errors
        print("Website login, closed-tab refresh, logout, account switch and interrupted save passed.")


if __name__ == "__main__":
    main()
