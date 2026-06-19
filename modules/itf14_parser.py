from __future__ import annotations

from typing import Any


def calculate_gtin14_check_digit(first_13: str) -> str:
    """Calculate a GTIN-14 check digit from the first 13 digits."""
    if len(first_13) != 13 or not first_13.isdigit():
        raise ValueError("GTIN-14 base must be 13 digits.")

    total = 0
    for index, digit in enumerate(reversed(first_13)):
        weight = 3 if index % 2 == 0 else 1
        total += int(digit) * weight

    return str((10 - (total % 10)) % 10)


def is_valid_gtin14(gtin: str | None) -> bool:
    cleaned = _clean_digits(gtin)
    if len(cleaned) != 14:
        return False
    return cleaned[-1] == calculate_gtin14_check_digit(cleaned[:13])


def parse_itf14_payload(payload: str | None) -> dict[str, Any]:
    """Parse ITF-14 carton/case barcodes, which carry only a GTIN-14."""
    cleaned = _clean_digits(payload)
    base = {
        "barcode_found": True,
        "payload": str(payload or "").strip(),
        "barcode_type": "ITF_14",
        "gtin": cleaned if len(cleaned) == 14 else None,
        "expiry_date": None,
        "best_before_date": None,
        "batch": None,
        "serial": None,
        "pack_level": "case",
        "parsed": {"01": cleaned} if len(cleaned) == 14 else {},
    }

    if len(cleaned) != 14:
        return {
            **base,
            "barcode_type": "UNKNOWN",
            "parse_error": "ITF-14 payload must be 14 digits.",
        }

    if not is_valid_gtin14(cleaned):
        return {
            **base,
            "parse_error": "Invalid GTIN-14 check digit.",
        }

    return {
        **base,
        "parse_error": None,
    }


def _clean_digits(value: str | None) -> str:
    return "".join(ch for ch in str(value or "").strip() if ch.isdigit())
