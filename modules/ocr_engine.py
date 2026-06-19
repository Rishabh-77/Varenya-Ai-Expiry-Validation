from __future__ import annotations

from functools import lru_cache
import os
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parents[1]
PADDLEX_CACHE_DIR = ROOT_DIR / ".paddlex_cache"
DEFAULT_OCR_PROFILE = "tiny"
DEFAULT_OCR_DEVICE = "gpu:0"
OCR_TEXT_BLOCK_CONFIDENCE_THRESHOLD = 0.70

OCR_PROFILES = {
    "tiny": {
        "det": "PP-OCRv6_tiny_det",
        "rec": "PP-OCRv6_tiny_rec",
        "limit_side_len": 960,
        "recognition_batch_size": 8,
    },
    "small": {
        "det": "PP-OCRv6_small_det",
        "rec": "PP-OCRv6_small_rec",
        "limit_side_len": 960,
        "recognition_batch_size": 8,
    },
    "medium": {
        "det": "PP-OCRv6_medium_det",
        "rec": "PP-OCRv6_medium_rec",
        "limit_side_len": 960,
        "recognition_batch_size": 8,
    },
}


def extract_text(image_path: str | Path) -> dict[str, Any]:
    """Extract OCR text with PaddleOCR when available, otherwise return a safe fallback."""
    paddle_result = _try_paddleocr(image_path)
    if paddle_result["engine_configured"]:
        return paddle_result

    tesseract_result = _try_tesseract(image_path)
    if tesseract_result["engine_configured"]:
        return tesseract_result

    return {
        "raw_text": "",
        "lines": [],
        "text_blocks": [],
        "confidence": 0.0,
        "engine": "not_configured",
        "engine_configured": False,
        "error": "No OCR engine is installed. Install PaddleOCR before processing scans.",
    }


def _try_paddleocr(image_path: str | Path) -> dict[str, Any]:
    try:
        ocr, device = _get_paddleocr()
        result = ocr.ocr(str(image_path))
    except Exception as exc:
        return {
            "raw_text": "",
            "lines": [],
            "text_blocks": [],
            "confidence": 0.0,
            "engine": "paddleocr",
            "device": os.environ.get("VARENYA_OCR_DEVICE", DEFAULT_OCR_DEVICE),
            "engine_configured": False,
            "error": str(exc),
        }

    raw_lines, raw_scores = _parse_paddle_result(result)
    lines, scores, ignored_blocks = _filter_low_confidence_blocks(raw_lines, raw_scores)

    confidence = sum(scores) / len(scores) if scores else 0.0
    return {
        "raw_text": "\n".join(lines),
        "lines": lines,
        "text_blocks": [
            {"text": text, "confidence": score} for text, score in zip(lines, scores)
        ],
        "confidence": confidence,
        "engine": "paddleocr",
        "device": device,
        "engine_configured": True,
        "error": None,
        "ignored_text_blocks": ignored_blocks,
    }


def _try_tesseract(image_path: str | Path) -> dict[str, Any]:
    try:
        import pytesseract
        from PIL import Image

        text = pytesseract.image_to_string(Image.open(image_path))
    except Exception as exc:
        return {
            "raw_text": "",
            "lines": [],
            "text_blocks": [],
            "confidence": 0.0,
            "engine": "tesseract",
            "engine_configured": False,
            "error": str(exc),
        }

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return {
        "raw_text": " ".join(lines),
        "lines": lines,
        "text_blocks": [{"text": line, "confidence": 0.80} for line in lines],
        "confidence": 0.80 if lines else 0.0,
        "engine": "tesseract",
        "engine_configured": True,
        "error": None,
    }


@lru_cache(maxsize=1)
def _get_paddleocr() -> tuple[Any, str]:
    PADDLEX_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("PADDLE_PDX_CACHE_HOME", str(PADDLEX_CACHE_DIR))
    os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
    os.environ.setdefault("PADDLE_PDX_ENABLE_MKLDNN_BYDEFAULT", "False")
    os.environ.setdefault("FLAGS_use_mkldnn", "0")
    os.environ.setdefault("PADDLEOCR_DISABLE_AUTO_LOGGING_CONFIG", "1")

    import paddle
    from paddleocr import PaddleOCR

    profile_name = os.environ.get("VARENYA_OCR_PROFILE", DEFAULT_OCR_PROFILE).lower()
    profile = OCR_PROFILES.get(profile_name, OCR_PROFILES[DEFAULT_OCR_PROFILE])
    device = os.environ.get("VARENYA_OCR_DEVICE", DEFAULT_OCR_DEVICE).strip()
    if not device:
        device = DEFAULT_OCR_DEVICE

    paddle.set_device(device)

    return PaddleOCR(
        text_detection_model_name=profile["det"],
        text_recognition_model_name=profile["rec"],
        text_det_limit_side_len=profile["limit_side_len"],
        text_recognition_batch_size=profile["recognition_batch_size"],
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        device=device,
    ), device


def _parse_paddle_result(result: Any) -> tuple[list[str], list[float]]:
    lines: list[str] = []
    scores: list[float] = []

    for page in result or []:
        if isinstance(page, dict):
            rec_texts = page.get("rec_texts") or []
            rec_scores = page.get("rec_scores") or []
            for text, score in zip(rec_texts, rec_scores):
                lines.append(str(text))
                scores.append(float(score))
            continue

        json_data = getattr(page, "json", None)
        if callable(json_data):
            try:
                data = json_data if isinstance(json_data, dict) else json_data()
                page_data = data.get("res", data) if isinstance(data, dict) else {}
                rec_texts = page_data.get("rec_texts") or []
                rec_scores = page_data.get("rec_scores") or []
                for text, score in zip(rec_texts, rec_scores):
                    lines.append(str(text))
                    scores.append(float(score))
                if rec_texts:
                    continue
            except Exception:
                pass

        for item in page or []:
            try:
                text, score = item[1]
            except Exception:
                continue
            lines.append(str(text))
            scores.append(float(score))

    return lines, scores


def _filter_low_confidence_blocks(
    lines: list[str], scores: list[float]
) -> tuple[list[str], list[float], list[dict[str, Any]]]:
    kept_lines: list[str] = []
    kept_scores: list[float] = []
    ignored_blocks: list[dict[str, Any]] = []

    for text, score in zip(lines, scores):
        if score < OCR_TEXT_BLOCK_CONFIDENCE_THRESHOLD:
            ignored_blocks.append({"text": text, "confidence": score})
            continue
        kept_lines.append(text)
        kept_scores.append(score)

    return kept_lines, kept_scores, ignored_blocks
