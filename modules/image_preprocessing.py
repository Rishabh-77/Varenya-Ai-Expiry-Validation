from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image, ImageFilter, ImageOps


ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_DIR = ROOT_DIR / "outputs" / "processed_images"


def preprocess_image(
    image_path: str | Path, output_dir: str | Path | None = None
) -> tuple[Path, dict[str, Any]]:
    """Create an OCR-friendly processed copy of an uploaded image."""
    input_path = Path(image_path)
    out_dir = Path(output_dir) if output_dir else DEFAULT_OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    output_path = out_dir / f"{input_path.stem}_processed.png"

    try:
        return _preprocess_with_cv2(input_path, output_path)
    except Exception as exc:  # OpenCV is optional for the POC.
        return _preprocess_with_pillow(input_path, output_path, str(exc))


def _preprocess_with_cv2(input_path: Path, output_path: Path) -> tuple[Path, dict[str, Any]]:
    import cv2
    import numpy as np

    image = cv2.imread(str(input_path))
    if image is None:
        raise ValueError("OpenCV could not read the image.")

    height, width = image.shape[:2]
    scale = min(1.0, 1600 / max(width, height))
    if scale < 1.0:
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    contrast = clahe.apply(gray)
    denoised = cv2.fastNlMeansDenoising(contrast, None, 10, 7, 21)
    kernel = np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]])
    sharpened = cv2.filter2D(denoised, -1, kernel)
    cv2.imwrite(str(output_path), sharpened)

    return output_path, {
        "engine": "opencv",
        "original_width": width,
        "original_height": height,
        "scale": scale,
    }


def _preprocess_with_pillow(
    input_path: Path, output_path: Path, fallback_error: str
) -> tuple[Path, dict[str, Any]]:
    image = Image.open(input_path)
    image = ImageOps.exif_transpose(image)
    original_width, original_height = image.size
    max_side = max(image.size)
    if max_side > 1600:
        scale = 1600 / max_side
        image = image.resize(
            (int(image.width * scale), int(image.height * scale)),
            Image.Resampling.LANCZOS,
        )
    else:
        scale = 1.0

    processed = ImageOps.grayscale(image)
    processed = ImageOps.autocontrast(processed)
    processed = processed.filter(ImageFilter.MedianFilter(size=3))
    processed = processed.filter(ImageFilter.SHARPEN)
    processed.save(output_path)

    return output_path, {
        "engine": "pillow",
        "original_width": original_width,
        "original_height": original_height,
        "scale": scale,
        "opencv_fallback_reason": fallback_error,
    }

