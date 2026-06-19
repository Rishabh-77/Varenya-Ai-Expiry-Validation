from __future__ import annotations

from datetime import date
from typing import Any


Decision = dict[str, Any]


def validate_scan(
    extracted: dict[str, Any],
    sku_record: dict[str, Any] | None,
    today: date | None = None,
    ocr_confidence_threshold: float = 0.75,
) -> Decision:
    """Apply fail-safe inwarding validation rules."""
    current_day = today or date.today()
    expiry_date = _parse_iso_date(extracted.get("expiry_date"))
    ocr_expiry = _parse_iso_date(extracted.get("ocr_expiry_date"))
    barcode_expiry = _parse_iso_date(extracted.get("barcode_expiry_date"))
    unlabelled_date = _parse_iso_date(extracted.get("unlabelled_date_candidate"))
    ocr_confidence = float(extracted.get("ocr_confidence") or 0.0)
    barcode_type = extracted.get("barcode_type")
    source = extracted.get("source") or extracted.get("extraction_source")

    if not expiry_date:
        if barcode_type == "ITF_14":
            return _decision(
                "SUPERVISOR REVIEW",
                "ITF-14 identified the carton SKU, but ITF-14 does not encode expiry and OCR did not find confirmed expiry evidence.",
                "MEDIUM",
                remaining_shelf_life_days=None,
                exception_code="ITF14_NO_EXPIRY_EVIDENCE",
            )
        if unlabelled_date:
            risk_warning = None
            if unlabelled_date < current_day:
                risk_warning = (
                    "The detected unlabelled date is in the past. "
                    "If this date represents expiry, the product is expired."
                )
            return _decision(
                "SUPERVISOR REVIEW",
                "Unlabelled date detected. Cannot confirm whether it represents expiry, MFG, packed date, or batch timestamp.",
                "MEDIUM",
                remaining_shelf_life_days=None,
                exception_code="UNLABELLED_DATE_DETECTED",
                risk_warning=risk_warning,
            )
        return _decision(
            "BLOCK",
            "No date or expiry evidence was detected from OCR or barcode.",
            "HIGH",
            remaining_shelf_life_days=None,
            exception_code="NO_DATE_FOUND",
        )

    if ocr_expiry and barcode_expiry and ocr_expiry != barcode_expiry:
        return _decision(
            "BLOCK",
            f"Barcode expiry {barcode_expiry.isoformat()} does not match OCR expiry {ocr_expiry.isoformat()}.",
            "HIGH",
            remaining_shelf_life_days=(expiry_date - current_day).days,
            exception_code="BARCODE_OCR_MISMATCH",
        )

    remaining_days = (expiry_date - current_day).days
    if expiry_date < current_day:
        return _decision(
            "REJECT",
            f"Product expired on {expiry_date.isoformat()}.",
            "HIGH",
            remaining_shelf_life_days=remaining_days,
            exception_code="EXPIRED_CONFIRMED",
        )

    if not sku_record:
        return _decision(
            "SUPERVISOR REVIEW",
            "SKU/GTIN was not found in the SKU master.",
            "MEDIUM",
            remaining_shelf_life_days=remaining_days,
            exception_code="UNKNOWN_SKU",
        )

    threshold = int(sku_record.get("min_shelf_life_days") or 0)
    if remaining_days < threshold:
        return _decision(
            "QUARANTINE",
            f"Remaining shelf life is {remaining_days} days; minimum required is {threshold} days.",
            "MEDIUM",
            remaining_shelf_life_days=remaining_days,
            exception_code="NEAR_EXPIRY",
        )

    if extracted.get("date_source") in {"direct_expiry", "calculated_from_mfg_best_before"}:
        if ocr_confidence < ocr_confidence_threshold:
            return _decision(
                "SUPERVISOR REVIEW",
                f"OCR confidence {ocr_confidence:.2f} is below threshold {ocr_confidence_threshold:.2f}.",
                "MEDIUM",
                remaining_shelf_life_days=remaining_days,
                exception_code="LOW_OCR_CONFIDENCE",
            )

    if source == "ITF14_PLUS_OCR":
        return _decision(
            "ACCEPT",
            "Carton SKU identified by ITF-14 and OCR expiry passed shelf-life validation.",
            "LOW",
            remaining_shelf_life_days=remaining_days,
            exception_code=None,
        )

    return _decision(
        "ACCEPT",
        "Product has sufficient remaining shelf life and expiry evidence passed validation.",
        "LOW",
        remaining_shelf_life_days=remaining_days,
        exception_code=None,
    )


def _decision(
    decision: str,
    reason: str,
    risk_level: str,
    remaining_shelf_life_days: int | None,
    exception_code: str | None = None,
    risk_warning: str | None = None,
) -> Decision:
    return {
        "decision": decision,
        "reason": reason,
        "risk_level": risk_level,
        "remaining_shelf_life_days": remaining_shelf_life_days,
        "exception_code": exception_code,
        "risk_warning": risk_warning,
    }


def _parse_iso_date(value: str | date | None) -> date | None:
    if value is None:
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None
