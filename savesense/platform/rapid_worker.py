"""Short-lived offline OCR process. Only normalized page results leave stdout."""

from __future__ import annotations

import json
import sys
from collections.abc import Iterator
from importlib import import_module
from io import BytesIO
from typing import Any

from .ocr_models import DETECTOR, ENGLISH, HINDI, model_dir, verify


class Recognizer:
    def __init__(self) -> None:
        root = model_dir()
        verify(root)
        # Optional packages are imported only by this child process.
        rapid = import_module("rapidocr")
        self.empty = import_module("rapidocr.main").RapidOCRError
        params = {
            "Global.use_cls": False,
            "Global.log_level": "error",
            "EngineConfig.onnxruntime.intra_op_num_threads": 2,
            "EngineConfig.onnxruntime.inter_op_num_threads": 1,
            "Det.model_path": str(root / DETECTOR),
            "Rec.ocr_version": rapid.OCRVersion.PPOCRV5,
            "Rec.model_type": rapid.ModelType.MOBILE,
        }
        self.readers = [
            rapid.RapidOCR(params={**params, "Rec.lang_type": language, "Rec.model_path": str(root / name)})
            for language, name in [(rapid.LangRec.EN, ENGLISH), (rapid.LangRec.DEVANAGARI, HINDI)]
        ]

    def read(self, image: Any) -> str:
        # Share the same detected lines across scripts, keeping their reading order.
        detector = self.readers[0]
        pixels, operations = detector.preprocess_img(detector.load_img(image))
        try:
            crops, _ = detector.detect_and_crop(pixels, operations)
        except self.empty:
            return ""
        english, hindi = (reader.recognize_txt(crops) for reader in self.readers)
        lines = []
        for en, en_score, hi, hi_score in zip(english.txts, english.scores, hindi.txts, hindi.scores):
            devanagari = any("\u0900" <= char <= "\u097f" for char in hi)
            text, score = (hi, hi_score) if devanagari and hi_score > en_score else (en, en_score)
            if score >= 0.5:
                lines.append(text)
        return "\n".join(lines)[:20000]


def pdf_images(document: Any) -> Iterator[Any]:
    for index in range(min(len(document), 25)):
        page = document[index]
        try:
            bitmap = page.render(scale=2200 / max(page.get_size()))
            try:
                yield bitmap.to_pil().convert("RGB")
            finally:
                bitmap.close()
        finally:
            page.close()


def scan(data: bytes, mime: str) -> tuple[list[dict[str, object]], int]:
    reader = Recognizer()
    if mime == "application/pdf":
        pdfium = import_module("pypdfium2")
        document = pdfium.PdfDocument(data)
        try:
            pages = [
                {"number": i, "text": reader.read(image)} for i, image in enumerate(pdf_images(document), 1)
            ]
            return pages, len(document)
        finally:
            document.close()
    image_module = import_module("PIL.Image")
    ops = import_module("PIL.ImageOps")
    with image_module.open(BytesIO(data), formats=["PNG", "JPEG", "WEBP"]) as image:
        if image.width * image.height > 40_000_000:
            raise ValueError("Image exceeds OCR pixel limit.")
        image.thumbnail((2200, 2200))
        text = reader.read(ops.exif_transpose(image).convert("RGB"))
    return [{"number": 1, "text": text}], 1


if __name__ == "__main__":
    pages, total = scan(sys.stdin.buffer.read(), sys.argv[1])
    print(json.dumps({"pages": pages, "total": total}))
