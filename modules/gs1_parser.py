from __future__ import annotations

import re
from datetime import date
from typing import Any
from urllib.parse import parse_qs, urlparse


AI_LABELS = {
    "01": "gtin",
    "10": "batch",
    "15": "best_before_date",
    "17": "expiry_date",
    "21": "serial",
}
FIXED_LENGTH_AIS = {
    "01": 14,
    "15": 6,
    "17": 6,
}
VARIABLE_LENGTH_AIS = {
    "10": 20,
    "21": 20,
}
GS1_GROUP_SEPARATOR = "\x1d"


def parse_gs1_date(value: str | None) -> str | None:
    """Parse GS1 YYMMDD dates into ISO dates."""
    if not value:
        return None
    digits = re.sub(r"\D", "", value)
    if len(digits) != 6:
        return None

    year = 2000 + int(digits[:2])
    month = int(digits[2:4])
    day = int(digits[4:6])

    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def parse_gs1_payload(payload: str | None) -> dict[str, Any]:
    """Parse a barcode, GS1 AI string, or GS1 Digital Link-style URL."""
    empty = {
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
    }
    if payload is None or not str(payload).strip():
        return empty

    raw_payload = str(payload).strip()
    cleaned = raw_payload.strip()

    if cleaned.startswith("]C1"):
        cleaned = cleaned[3:]

    if cleaned.startswith(("http://", "https://")):
        return _parse_digital_link(cleaned, raw_payload)

    if "(" in cleaned and ")" in cleaned:
        parsed = _parse_parenthesized_ai(cleaned)
        return _result_from_ai_map(raw_payload, "GS1_AI", parsed)

    if _looks_like_compact_gs1(cleaned):
        ai_map, parse_error = _parse_compact_ai(cleaned)
        return _result_from_ai_map(
            raw_payload,
            "GS1_128",
            ai_map,
            parse_error=parse_error,
        )

    digits = re.sub(r"\D", "", cleaned)
    if digits == cleaned and len(digits) in {8, 12, 13, 14}:
        return {
            **empty,
            "barcode_found": True,
            "payload": raw_payload,
            "barcode_type": "EAN_UPC",
            "gtin": digits,
            "parsed": {"01": digits},
        }

    return {
        **empty,
        "barcode_found": True,
        "payload": raw_payload,
        "barcode_type": "UNKNOWN",
        "parse_error": "Unsupported or non-GS1 barcode payload.",
    }


def _parse_parenthesized_ai(payload: str) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for ai, value in re.findall(r"\((\d{2})\)([^()]*)", payload):
        parsed[ai] = value.strip()
    return parsed


def _looks_like_compact_gs1(payload: str) -> bool:
    if not payload:
        return False
    normalized = payload.replace(GS1_GROUP_SEPARATOR, "")
    return (
        normalized.startswith("01")
        and len(normalized) >= 16
        or normalized.startswith(("15", "17"))
        and len(normalized) >= 8
    )


def _parse_compact_ai(payload: str) -> tuple[dict[str, str], str | None]:
    """Parse compact GS1-128 AI strings returned by barcode decoders."""
    parsed: dict[str, str] = {}
    index = 0
    length = len(payload)

    while index < length:
        if payload[index] == GS1_GROUP_SEPARATOR:
            index += 1
            continue

        ai = payload[index : index + 2]
        if ai in FIXED_LENGTH_AIS:
            value_length = FIXED_LENGTH_AIS[ai]
            value_start = index + 2
            value_end = value_start + value_length
            value = payload[value_start:value_end]
            if len(value) != value_length or not value.isdigit():
                return parsed, f"Invalid value after GS1 AI {ai}."
            parsed[ai] = value
            index = value_end
            continue

        if ai in VARIABLE_LENGTH_AIS:
            value_start = index + 2
            separator_index = payload.find(GS1_GROUP_SEPARATOR, value_start)
            if separator_index >= 0:
                value = payload[value_start:separator_index]
                index = separator_index + 1
            else:
                value = payload[value_start:]
                index = length

            value = value.strip()
            if not value:
                return parsed, f"Missing value after GS1 AI {ai}."
            parsed[ai] = value[: VARIABLE_LENGTH_AIS[ai]]
            continue

        return parsed, f"Unsupported GS1 AI at position {index}: {ai}."

    return parsed, None


def _parse_digital_link(payload: str, raw_payload: str) -> dict[str, Any]:
    parsed_url = urlparse(payload)
    segments = [part for part in parsed_url.path.split("/") if part]
    ai_map: dict[str, str] = {}

    index = 0
    while index + 1 < len(segments):
        ai = segments[index]
        value = segments[index + 1]
        if ai in AI_LABELS:
            ai_map[ai] = value
            index += 2
        else:
            index += 1

    query_values = parse_qs(parsed_url.query)
    for ai, values in query_values.items():
        if ai in AI_LABELS and values:
            ai_map[ai] = values[0]

    return _result_from_ai_map(raw_payload, "GS1_DIGITAL_LINK", ai_map)


def _result_from_ai_map(
    raw_payload: str,
    barcode_type: str,
    ai_map: dict[str, str],
    parse_error: str | None = None,
) -> dict[str, Any]:
    expiry_date = parse_gs1_date(ai_map.get("17"))
    best_before_date = parse_gs1_date(ai_map.get("15"))
    if ai_map.get("17") and not expiry_date:
        parse_error = "Invalid GS1 expiry date after AI 17."
    if ai_map.get("15") and not best_before_date:
        parse_error = "Invalid GS1 best-before date after AI 15."

    return {
        "barcode_found": True,
        "payload": raw_payload,
        "barcode_type": barcode_type,
        "gtin": ai_map.get("01"),
        "expiry_date": expiry_date,
        "best_before_date": best_before_date,
        "batch": ai_map.get("10"),
        "serial": ai_map.get("21"),
        "parsed": ai_map,
        "parse_error": parse_error
        if parse_error
        else None
        if ai_map
        else "No supported GS1 application identifiers found.",
    }
