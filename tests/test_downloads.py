import hashlib
import io
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import setup_chat
import setup_semantic


class Downloads(unittest.TestCase):
    def test_pins_and_cache(self):
        for module in (setup_chat, setup_semantic):
            for pin in (module.MODEL_SHA256, module.TOKENIZER_SHA256):
                self.assertRegex(pin, r"^[a-f0-9]{64}$")
        with TemporaryDirectory() as folder, patch("setup_semantic.urlopen") as fetch:
            path = Path(folder) / "tokenizer.json"
            fetch.return_value = io.BytesIO(b"expected")
            pin = hashlib.sha256(b"expected").hexdigest()
            setup_semantic.download(path, "test", pin)
            setup_semantic.download(path, "test", pin)
            self.assertEqual(path.read_bytes(), b"expected")
            path.write_bytes(b"changed")
            with self.assertRaises(RuntimeError):
                setup_semantic.download(path, "test", pin)
            fetch.assert_called_once()

    def test_bad_download_never_published(self):
        with TemporaryDirectory() as folder, patch("setup_semantic.urlopen", return_value=io.BytesIO(b"bad")):
            with self.assertRaises(RuntimeError):
                setup_semantic.download(Path(folder) / "model.onnx", "test", setup_chat.MODEL_SHA256)
            self.assertEqual(list(Path(folder).iterdir()), [])
