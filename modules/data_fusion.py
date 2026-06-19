from __future__ import annotations

from typing import Any

from .sku_lookup import normalize_gtin


OCR_CONFIDENCE_THRESHOLD = 0.75


def fuse_extraction_data(
    parsed_ocr: dict[str, Any],
    barcode: dict[str, Any],
    ocr: dict[str, Any],
    processing_mode: str = "Real OCR/Barcode Mode",
) -> dict[str, Any]:
    """Merge OCR, barcode, and fallback SKU evidence into one validation payload."""
    barcode_type = barcode.get("barcode_type")
    barcode_expiry = barcode.get("expiry_date") or barcode.get("best_before_date")
    ocr_expiry = parsed_ocr.get("expiry_date")
    final_expiry = ocr_expiry or barcode_expiry
    confidence = float(ocr.get("confidence") or 0.0)
    date_candidates = parsed_ocr.get("date_candidates") or []
    first_unlabelled_date = next(
        (
            candidate["date"]
            for candidate in date_candidates
            if candidate.get("label") == "Unknown"
        ),
        None,
    ) if date_candidates and not final_expiry else None
    source = _source_label(
        processing_mode=processing_mode,
        barcode_type=barcode_type,
        ocr_expiry=ocr_expiry,
        barcode_expiry=barcode_expiry,
        confidence=confidence,
        unlabelled_date_detected=bool(first_unlabelled_date),
    )

    return {
        "gtin": normalize_gtin(barcode.get("gtin")),
        "barcode_type": barcode_type,
        "expiry_date": final_expiry,
        "final_expiry": final_expiry,
        "ocr_expiry": ocr_expiry,
        "barcode_expiry": barcode_expiry,
        "ocr_expiry_date": ocr_expiry,
        "barcode_expiry_date": barcode_expiry,
        "mfg_date": parsed_ocr.get("mfg_date"),
        "batch": barcode.get("batch") or parsed_ocr.get("batch"),
        "date_source": parsed_ocr.get("date_source") or ("barcode" if barcode_expiry else None),
        "date_candidates": date_candidates,
        "time_candidates": parsed_ocr.get("time_candidates") or [],
        "unlabelled_date_candidate": first_unlabelled_date,
        "unlabelled_date_detected": bool(first_unlabelled_date),
        "ocr_confidence": confidence,
        "source": source,
        "extraction_source": source,
        "processing_mode": processing_mode,
        "mismatch_status": _mismatch_status(ocr_expiry, barcode_expiry),
        "manual_entry_locked": True,
        "manual_entry_status": _manual_entry_status(final_expiry),
        "supervisor_review_required": final_expiry is None or confidence < OCR_CONFIDENCE_THRESHOLD,
    }


def _source_label(
    processing_mode: str,
    barcode_type: str | None,
    ocr_expiry: str | None,
    barcode_expiry: str | None,
    confidence: float,
    unlabelled_date_detected: bool,
) -> str:
    if barcode_type == "ITF_14":
        return "ITF14_PLUS_OCR" if ocr_expiry else "ITF14_NO_EXPIRY_EVIDENCE"
    if ocr_expiry and barcode_expiry and ocr_expiry == barcode_expiry:
        return "OCR_AND_BARCODE_MATCH"
    if ocr_expiry and barcode_expiry and ocr_expiry != barcode_expiry:
        return "OCR_BARCODE_MISMATCH"
    if barcode_expiry:
        return "BARCODE_GS1"
    if ocr_expiry:
        if confidence < OCR_CONFIDENCE_THRESHOLD:
            return "REAL_OCR_LOW_CONFIDENCE"
        return "REAL_OCR"
    if unlabelled_date_detected:
        return "UNLABELLED_DATE_DETECTED"
    return "NO_EXPIRY_EVIDENCE"


def _mismatch_status(ocr_expiry: str | None, barcode_expiry: str | None) -> str:
    if ocr_expiry and barcode_expiry and ocr_expiry != barcode_expiry:
        return "MISMATCH"
    if ocr_expiry and barcode_expiry:
        return "MATCH"
    return "NOT_APPLICABLE"


def _manual_entry_status(final_expiry: str | None) -> str:
    if final_expiry:
        return "LOCKED_MACHINE_VERIFIED"
    return "LOCKED_REVIEW_REQUIRED"
