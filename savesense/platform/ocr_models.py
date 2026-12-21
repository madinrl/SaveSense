"""Only setup_ocr.py installs assets. Inference uses verified local files."""

import hashlib
import os
from pathlib import Path

DETECTOR = "PP-OCRv6_det_small.onnx"
ENGLISH = "en_PP-OCRv5_rec_mobile.onnx"
HINDI = "devanagari_PP-OCRv5_rec_mobile.onnx"
# RapidAI/RapidOCR default_models.yaml, release 3.10.1.
PINS = {
    DETECTOR: "090f04abcd9d9a7498bc4ebf677e4cb9bdce1fe4197ddb7e529f1ef44e1ff94f",
    ENGLISH: "c3461add59bb4323ecba96a492ab75e06dda42467c9e3d0c18db5d1d21924be8",
    HINDI: "d6f0a906580e3fa6b324a318718f1f31f268b6ea8ef985f91c2012a37f52c91e",
}


def model_dir() -> Path:
    return Path(os.environ.get("SAVESENSE_OCR_DIR", "~/.cache/savesense/ocr")).expanduser().resolve()


def verify(root: Path) -> None:
    for name, pin in PINS.items():
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != pin:
            raise RuntimeError(f"Invalid OCR checksum for {name}. Remove that file and rerun setup_ocr.py.")
