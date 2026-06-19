from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .gs1_parser import parse_gs1_payload
from .itf14_parser import is_valid_gtin14, parse_itf14_payload


ITF14_SYMBOLOGIES = {
    "I25",
    "ITF",
    "ITF14",
    "INTERLEAVED2OF5",
    "INTERLEAVED_2_OF_5",
    "INTERLEAVED 2 OF 5",
}


def decode_barcode(image_path: str | Path) -> dict[str, Any]:
    """Decode barcode/QR data from an uploaded image."""
    pyzbar_result = _try_pyzbar(image_path)
    if pyzbar_result.get("barcode_found"):
        return pyzbar_result

    cv2_result = _try_cv2_qr(image_path)
    if cv2_result.get("barcode_found"):
        return cv2_result

    return {
        "barcode_found": False,
        "payload": "",
        "barcode_type": "NONE",
        "gtin": None,
        "expiry_date": None,
        "best_before_date": None,
        "batch": None,
        "serial": None,
        "parsed": {},
        "parse_error": None,
        "decoder": "not_configured_or_not_found",
        "decoder_errors": [
            pyzbar_result.get("decoder_error"),
            cv2_result.get("decoder_error"),
        ],
    }


def _try_pyzbar(image_path: str | Path) -> dict[str, Any]:
    try:
        from PIL import Image
        from pyzbar.pyzbar import decode

        decoded = decode(Image.open(image_path))
    except Exception as exc:
        return {"barcode_found": False, "decoder_error": str(exc)}

    if not decoded:
        return {"barcode_found": False, "decoder_error": None}

    payload = decoded[0].data.decode("utf-8", errors="replace")
    symbology = str(decoded[0].type)
    parsed = _classify_and_parse_barcode(payload, symbology)
    parsed["decoder"] = "pyzbar"
    parsed["symbology"] = symbology
    return parsed


def _try_cv2_qr(image_path: str | Path) -> dict[str, Any]:
    try:
        import cv2

        image = cv2.imread(str(image_path))
        detector = cv2.QRCodeDetector()
        payload, _, _ = detector.detectAndDecode(image)
    except Exception as exc:
        return {"barcode_found": False, "decoder_error": str(exc)}

    if not payload:
        return {"barcode_found": False, "decoder_error": None}

    symbology = "QRCODE"
    parsed = _classify_and_parse_barcode(payload, symbology)
    parsed["decoder"] = "opencv_qr"
    parsed["symbology"] = symbology
    return parsed


def _classify_and_parse_barcode(payload: str, symbology: str | None) -> dict[str, Any]:
    normalized = _normalize_symbology(symbology)
    digit_payload = "".join(ch for ch in payload.strip() if ch.isdigit())

    if normalized in {_normalize_symbology(value) for value in ITF14_SYMBOLOGIES} or (
        len(digit_payload) == 14 and not normalized
    ):
        parsed = parse_itf14_payload(payload)
        parsed["symbology"] = symbology
        return parsed

    parsed = parse_gs1_payload(payload)
    parsed["symbology"] = symbology
    parsed["barcode_type"] = _barcode_type_for_symbology(symbology, parsed)
    return parsed


def _barcode_type_for_symbology(symbology: str | None, parsed: dict[str, Any]) -> str:
    normalized = _normalize_symbology(symbology)
    is_gs1 = bool(parsed.get("gtin") and (parsed.get("expiry_date") or parsed.get("batch")))
    is_digital_link = parsed.get("barcode_type") == "GS1_DIGITAL_LINK"

    if parsed.get("barcode_type") == "ITF_14":
        return "ITF_14"
    if is_gs1 and normalized == "CODE128":
        return "GS1_128"
    if is_digital_link and normalized in {"QRCODE", "QR"}:
        return "GS1_DIGITAL_LINK_QR"
    if is_gs1 and normalized in {"QRCODE", "QR"}:
        return "GS1_QR"
    if is_digital_link and normalized in {"DATAMATRIX", "DATA_MATRIX"}:
        return "GS1_DIGITAL_LINK_DATAMATRIX"
    if is_gs1 and normalized in {"DATAMATRIX", "DATA_MATRIX"}:
        return "GS1_DATAMATRIX"
    if normalized == "EAN13":
        return "EAN_13"
    if normalized == "EAN8":
        return "EAN_8"
    if normalized in {"UPCA", "UPCE"}:
        return normalized
    return symbology or parsed.get("barcode_type") or "UNKNOWN"


def _normalize_symbology(symbology: str | None) -> str:
    return (symbology or "").replace("-", "").replace("_", "").replace(" ", "").upper()


def itf14_from_ocr_text(raw_text: str | None) -> dict[str, Any] | None:
    """Use OCR human-readable carton GTIN text when barcode bars are not decodable."""
    if not raw_text:
        return None

    for candidate in _gtin14_candidates(raw_text):
        if not is_valid_gtin14(candidate):
            continue
        parsed = parse_itf14_payload(candidate)
        parsed["decoder"] = "ocr_text_fallback"
        parsed["symbology"] = "ITF14_TEXT"
        parsed["barcode_note"] = (
            "Barcode bars were not decoded; ITF-14 carton GTIN was recovered from OCR text."
        )
        return parsed

    return None


def _gtin14_candidates(raw_text: str) -> list[str]:
    return [
        match.group(0)
        for match in re.finditer(r"(?<!\d)\d{14}(?!\d)", raw_text)
    ]
