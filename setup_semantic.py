"""Install the optional, offline semantic search runtime into SaveSense's data directory."""
import hashlib
import subprocess
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent / "data" / "semantic"
SOURCE = "https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve"
TOKENIZER_REVISION = "5641a7880f40ebf4035d05e60c5f9b7a9c272c84"
MODEL_SHA256 = "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21"


TOKENIZER_SHA256 = "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037"


def download(destination, url, sha256):
    name = destination.name
    if destination.exists():
        with destination.open("rb") as cached:
            checksum = hashlib.sha256()
            for chunk in iter(lambda: cached.read(1024 * 1024), b""):
                checksum.update(chunk)
        if checksum.hexdigest() != sha256:
            raise RuntimeError(f"Invalid cached {name}. Remove the file and retry setup.")
        return
    print(f"Downloading {name}...", flush=True)
    temporary = None
    try:
        with NamedTemporaryFile(dir=destination.parent, delete=False) as output:
            temporary = Path(output.name)
            digest = hashlib.sha256()
            with urlopen(url, timeout=30) as response:
                while chunk := response.read(1024 * 1024):
                    digest.update(chunk)
                    output.write(chunk)
        if digest.hexdigest() != sha256:
            raise RuntimeError(f"The download checksum did not match for {name}.")
        temporary.replace(destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def setup():
    ROOT.mkdir(parents=True, exist_ok=True)
    download(ROOT / "model.onnx", f"{SOURCE}/main/onnx/model_quint8_avx2.onnx?download=true", MODEL_SHA256)
    download(ROOT / "tokenizer.json", f"{SOURCE}/{TOKENIZER_REVISION}/tokenizer.json?download=true", TOKENIZER_SHA256)
    packages = ROOT / "deps"
    if not all((packages / name / "__init__.py").is_file() for name in ("onnxruntime", "tokenizers", "numpy")):
        subprocess.run([
            sys.executable, "-m", "pip", "--disable-pip-version-check", "install",
            "--only-binary=:all:", "--target", str(packages), "onnxruntime", "tokenizers", "numpy",
        ], check=True)
    print("Semantic search is ready. Restart SaveSense to enable it.", flush=True)


if __name__ == "__main__":
    setup()
