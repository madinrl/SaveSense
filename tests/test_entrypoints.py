"""Exercise the Windows launchers' Python arguments without starting a real library."""
import runpy
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import server
from savesense.api import server as runtime

ROOT = Path(__file__).resolve().parents[1]


class EntryPoints(unittest.TestCase):
    def test_compatibility_import(self) -> None:
        self.assertIs(server, runtime)

    def test_script_and_launcher_modes(self) -> None:
        for args in ([], ["--open"], ["--beta", "--open"], ["--container"]):
            with (
                self.subTest(args=args),
                patch.object(runtime, "start_server") as start,
                patch.object(threading, "excepthook"),
                patch.object(sys, "argv", ["server.py", *args]),
            ):
                runpy.run_path(str(ROOT / "server.py"), run_name="__main__")
                start.assert_called_once_with(beta="--beta" in args, container="--container" in args)

    def test_container_port_is_fixed_and_native_defaults_to_loopback(self):
        for container, host in [(False, "127.0.0.1"), (True, "0.0.0.0")]:
            with (
                patch.object(runtime, "initialize"),
                patch.object(runtime, "LocalServer", side_effect=OSError(98, "busy")) as bind,
                self.assertRaises(OSError),
            ):
                runtime.start_server(container=container)
            self.assertEqual(bind.call_args_list[0].args[0], (host, 8765))
            self.assertEqual(bind.call_count, 1 if container else 2)

    def test_share_target_and_module_assets(self) -> None:
        modules = (ROOT / "static" / "js").glob("*.js")
        for module in modules:
            route = "/js/" + module.name
            path, mime = runtime.ASSETS[route]
            self.assertEqual(runtime.ROOT / "static" / path, module)
            self.assertTrue(mime.startswith("text/javascript"))
        for route in ("/share-worker.js", "/manifest.webmanifest", "/app.js"):
            self.assertIn(route, runtime.ASSETS)
