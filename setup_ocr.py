"""One-time installation of pinned RapidOCR model files."""
from importlib.metadata import distribution
from pathlib import Path

from savesense.platform.ocr_models import DETECTOR, PINS, model_dir, verify
from setup_semantic import download

SOURCE = "https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv5/rec"


def setup() -> None:
    root = model_dir()
    root.mkdir(parents=True, exist_ok=True)
    # The pinned wheel already contains the detector. Verify it like a remote asset.
    detector = distribution("rapidocr").locate_file(f"rapidocr/models/{DETECTOR}")
    for name, pin in PINS.items():
        source = Path(str(detector)).resolve().as_uri() if name == DETECTOR else f"{SOURCE}/{name}"
        download(root / name, source, pin)
    verify(root)
    print("RapidOCR models verified. Restart SaveSense and retry any failed imports.")


if __name__ == "__main__":
    setup()
