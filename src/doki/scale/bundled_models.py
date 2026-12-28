"""Offline model files and SHA-256 values from RapidOCR 3.10.0 default_models.yaml."""

import hashlib
from pathlib import Path

MODELS = {
    "Det": (
        "PP-OCRv6_det_small.onnx",
        "090f04abcd9d9a7498bc4ebf677e4cb9bdce1fe4197ddb7e529f1ef44e1ff94f",
    ),
    "Cls": (
        "ch_ppocr_mobile_v2.0_cls_mobile.onnx",
        "e47acedf663230f8863ff1ab0e64dd2d82b838fceb5957146dab185a89d6215c",
    ),
    "Rec": (
        "PP-OCRv6_rec_small.onnx",
        "6f327246b50388f3c176ae304bd95767ea6dc0c9ae92153ef8cbe210b3c14884",
    ),
}


def model_parameters(directory: Path) -> dict[str, str]:
    """Bypass RapidOCR's download/cache path without losing its checksum checks."""
    params = {}
    for component, (name, expected) in MODELS.items():
        path = directory / name
        with path.open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != expected:
                raise ValueError(f"OCRモデルの SHA-256 が一致しません: {path}")
        params[f"{component}.model_path"] = str(path)
    return params
