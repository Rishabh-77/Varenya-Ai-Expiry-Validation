from __future__ import annotations

import calendar
import re
from datetime import date, timedelta
from typing import Any


MONTHS = {
    "JAN": 1,
    "JANUARY": 1,
    "FEB": 2,
    "FEBRUARY": 2,
    "MAR": 3,
    "MARCH": 3,
    "APR": 4,
    "APRIL": 4,
    "MAY": 5,
    "JUN": 6,
    "JUNE": 6,
    "JUL": 7,
    "JULY": 7,
    "AUG": 8,
    "AUGUST": 8,
    "SEP": 9,
    "SEPT": 9,
    "SEPTEMBER": 9,
    "OCT": 10,
    "OCTOBER": 10,
    "NOV": 11,
    "NOVEMBER": 11,
    "DEC": 12,
    "DECEMBER": 12,
}

MONTH_PATTERN = "|".join(sorted(MONTHS.keys(), key=len, reverse=True))
DATE_VALUE_PATTERN = (
    r"(?:\d{4}[\/\-.]\d{1,2}[\/\-.]\d{1,2}"
    r"|\d{1,2}[\/\-.]\d{1,2}[\/\-.]\d{2,4}"
    rf"|\d{{1,2}}\s*(?:{MONTH_PATTERN})\s*\d{{2,4}}"
    rf"|(?:{MONTH_PATTERN})\s*\d{{1,2}},?\s*\d{{2,4}}"
    rf"|(?:{MONTH_PATTERN})\s*\d{{4}}"
    r"|\d{1,2}[\/\-.]\d{4})"
)
TIME_VALUE_PATTERN = r"\b(?:[01]?\d|2[0-3])[:.][0-5]\d\b"
EXPIRY_KEYWORD_PATTERN = (
    r"(?:EXP(?:IRY)?(?:\s*DATE)?|USE\s*BY|BBE?|BEST\s*BEFORE|VALID\s*TILL)"
)
MFG_KEYWORD_PATTERN = (
    r"(?:MFG|MFD|MANUFACTURED|MANUFACTURING|PKD|PACKED(?:\s*ON)?)"
)


def extract_dates_and_batch(
    raw_text: str | None, lines: list[str] | None = None
) -> dict[str, Any]:
    """Extract expiry, MFG/PKD date, best-before duration, and batch fields."""
    text = normalize_ocr_text(raw_text or "")
    normalized_lines = _normalize_lines(lines, raw_text or "")
    contextual_dates = _extract_contextual_dates(normalized_lines)
    direct_expiry = _extract_keyword_date(
        text,
        EXPIRY_KEYWORD_PATTERN,
        context="expiry",
    )
    mfg_date = _extract_keyword_date(
        text,
        MFG_KEYWORD_PATTERN,
        context="mfg",
    )
    best_before = _extract_best_before_duration(text)
    batch = _extract_batch(text, normalized_lines)
    date_candidates = _extract_date_candidates(text, normalized_lines)
    time_candidates = _extract_time_candidates(text)

    expiry_date = direct_expiry or contextual_dates.get("expiry")
    mfg_date = mfg_date or contextual_dates.get("mfg")
    date_source = "direct_expiry" if direct_expiry else None
    if not date_source and contextual_dates.get("expiry"):
        date_source = "direct_expiry"

    if not expiry_date and mfg_date and best_before:
        expiry_date = add_duration(mfg_date, best_before["value"], best_before["unit"])
        date_source = "calculated_from_mfg_best_before"

    return {
        "raw_text": raw_text or "",
        "normalized_text": text,
        "mfg_date": mfg_date.isoformat() if mfg_date else None,
        "expiry_date": expiry_date.isoformat() if expiry_date else None,
        "batch": batch,
        "best_before": best_before,
        "date_source": date_source,
        "date_candidates": date_candidates,
        "time_candidates": time_candidates,
        "unlabelled_date_detected": bool(
            not expiry_date
            and any(candidate.get("label") == "Unknown" for candidate in date_candidates)
        ),
    }


def normalize_ocr_text(text: str) -> str:
    cleaned = text.upper()
    cleaned = cleaned.replace("\n", " ")
    cleaned = re.sub(r"[\u2010-\u2015]", "-", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip()


def parse_date_value(value: str, context: str = "expiry") -> date | None:
    candidate = re.sub(r"\s+", " ", value.strip().upper().replace(",", " "))
    candidate = candidate.replace(".", "-")

    iso_match = re.fullmatch(r"(\d{4})[\/\-](\d{1,2})[\/\-](\d{1,2})", candidate)
    if iso_match:
        year, month, day = map(int, iso_match.groups())
        return _safe_date(year, month, day)

    numeric_match = re.fullmatch(r"(\d{1,2})[\/\-](\d{1,2})[\/\-](\d{2,4})", candidate)
    if numeric_match:
        first, second, year_raw = numeric_match.groups()
        year = normalize_year(int(year_raw))
        first_i = int(first)
        second_i = int(second)

        if first_i > 12:
            day, month = first_i, second_i
        elif second_i > 12:
            day, month = second_i, first_i
        else:
            day, month = first_i, second_i
        return _safe_date(year, month, day)

    numeric_month_year = re.fullmatch(r"(\d{1,2})[\/\-](\d{4})", candidate)
    if numeric_month_year:
        month = int(numeric_month_year.group(1))
        year = int(numeric_month_year.group(2))
        day = _month_boundary_day(year, month, context)
        return _safe_date(year, month, day)

    tokens = candidate.split()
    if len(tokens) == 3 and tokens[1] in MONTHS:
        day = int(tokens[0])
        month = MONTHS[tokens[1]]
        year = normalize_year(int(tokens[2]))
        return _safe_date(year, month, day)

    if len(tokens) == 3 and tokens[0] in MONTHS:
        month = MONTHS[tokens[0]]
        day = int(tokens[1])
        year = normalize_year(int(tokens[2]))
        return _safe_date(year, month, day)

    if len(tokens) == 2 and tokens[0] in MONTHS:
        month = MONTHS[tokens[0]]
        year = normalize_year(int(tokens[1]))
        day = _month_boundary_day(year, month, context)
        return _safe_date(year, month, day)

    return None


def normalize_year(year: int) -> int:
    if year < 100:
        return 2000 + year
    return year


def add_duration(start: date, value: int, unit: str) -> date:
    unit_upper = unit.upper()
    if unit_upper.startswith("DAY"):
        return start + timedelta(days=value)
    if unit_upper.startswith("MONTH"):
        return add_months(start, value)
    if unit_upper.startswith("YEAR"):
        return add_months(start, value * 12)
    return start


def add_months(start: date, months: int) -> date:
    month_index = start.month - 1 + months
    year = start.year + month_index // 12
    month = month_index % 12 + 1
    day = min(start.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _extract_keyword_date(text: str, keyword_pattern: str, context: str) -> date | None:
    pattern = rf"{keyword_pattern}\s*(?:DATE)?\s*[:\-]?\s*({DATE_VALUE_PATTERN})"
    match = re.search(pattern, text)
    if not match:
        return None
    return parse_date_value(match.group(1), context=context)


def _normalize_lines(lines: list[str] | None, raw_text: str) -> list[str]:
    source_lines = lines if lines else raw_text.splitlines()
    normalized = [normalize_ocr_text(line) for line in source_lines if line and line.strip()]
    return normalized or ([normalize_ocr_text(raw_text)] if raw_text.strip() else [])


def _extract_contextual_dates(lines: list[str]) -> dict[str, date]:
    classified: dict[str, date] = {}
    for index, line in enumerate(lines):
        for match in re.finditer(DATE_VALUE_PATTERN, line):
            raw_value = match.group(0).strip()
            if should_ignore_date_candidate(line, raw_value):
                continue
            parsed = parse_date_value(raw_value, context="expiry")
            if not parsed:
                continue
            label = _classify_date_from_context(lines, index, match.start())
            if label == "Expiry" and "expiry" not in classified:
                classified["expiry"] = parsed
            elif label == "MFG" and "mfg" not in classified:
                classified["mfg"] = parsed
    return classified


def _classify_date_from_context(
    lines: list[str], index: int, date_start: int | None = None
) -> str:
    current_line = lines[index]
    if date_start is not None:
        label = _nearest_label_before_date(current_line[:date_start])
        if label:
            return label

    for context_index in range(index - 1, max(-1, index - 3), -1):
        label = _nearest_label_before_date(lines[context_index])
        if label:
            return label

    if index + 1 < len(lines):
        label = _nearest_label_before_date(lines[index + 1])
        if label:
            return label

    return "Unknown"


def _nearest_label_before_date(context: str) -> str | None:
    expiry_positions = [match.start() for match in re.finditer(EXPIRY_KEYWORD_PATTERN, context)]
    mfg_positions = [match.start() for match in re.finditer(MFG_KEYWORD_PATTERN, context)]

    if not expiry_positions and not mfg_positions:
        return None
    if expiry_positions and (not mfg_positions or max(expiry_positions) > max(mfg_positions)):
        return "Expiry"
    return "MFG"


def _extract_best_before_duration(text: str) -> dict[str, Any] | None:
    match = re.search(
        r"BEST\s*BEFORE\s+(\d{1,2})\s+(DAY|DAYS|MONTH|MONTHS|YEAR|YEARS)"
        r"(?:\s+(?:FROM|AFTER)\s+(?:MFG|MFD|MANUFACTURE|MANUFACTURING|PKD|PACKED))?",
        text,
    )
    if not match:
        return None
    return {"value": int(match.group(1)), "unit": match.group(2).upper()}


def _extract_date_candidates(text: str, lines: list[str] | None = None) -> list[dict[str, str]]:
    candidates: list[dict[str, str]] = []
    seen: set[str] = set()

    if lines:
        for index, line in enumerate(lines):
            for match in re.finditer(DATE_VALUE_PATTERN, line):
                raw_value = match.group(0).strip()
                if should_ignore_date_candidate(line, raw_value):
                    continue
                parsed = parse_date_value(raw_value, context="expiry")
                if not parsed:
                    continue
                iso_value = parsed.isoformat()
                if iso_value in seen:
                    continue
                seen.add(iso_value)
                candidates.append(
                    {
                        "raw": raw_value,
                        "date": iso_value,
                        "label": _classify_date_from_context(lines, index, match.start()),
                    }
                )
        return candidates

    for match in re.finditer(DATE_VALUE_PATTERN, text):
        raw_value = match.group(0).strip()
        if should_ignore_date_candidate(text, raw_value):
            continue
        parsed = parse_date_value(raw_value, context="expiry")
        if not parsed:
            continue
        iso_value = parsed.isoformat()
        if iso_value in seen:
            continue
        seen.add(iso_value)
        candidates.append(
            {
                "raw": raw_value,
                "date": iso_value,
                "label": "Unknown",
            }
        )
    return candidates


def should_ignore_date_candidate(line: str, raw_candidate: str) -> bool:
    text = normalize_ocr_text(line)
    candidate = raw_candidate.strip().upper()

    if "HTTP://" in text or "HTTPS://" in text:
        return True

    if any(marker in text for marker in ("/01/", "/10/", "/15/", "/17/", "/21/")):
        return True

    if "GTIN" in text:
        return True

    if candidate.startswith(("01/", "10/", "15/", "17/", "21/")):
        return True

    compact_digits = re.sub(r"\D", "", text)
    if len(compact_digits) >= 18 and candidate.replace("/", "").isdigit():
        return True

    return False


def _extract_time_candidates(text: str) -> list[str]:
    candidates: list[str] = []
    seen: set[str] = set()
    for match in re.finditer(TIME_VALUE_PATTERN, text):
        raw_value = match.group(0).replace(".", ":")
        if raw_value in seen:
            continue
        seen.add(raw_value)
        candidates.append(raw_value)
    return candidates


def _extract_batch(text: str, lines: list[str] | None = None) -> str | None:
    if lines:
        batch = _extract_batch_from_lines(lines)
        if batch:
            return batch

    for match in re.finditer(
        r"(?:LOT(?:\s*NO\.?)?|BATCH\s*(?:AI|NO\.?)?|B\.?\s*NO\.?)"
        r"\s*(?:\(\s*10\s*\))?\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-]{2,})",
        text,
    ):
        candidate = match.group(1)
        if _is_valid_batch_candidate(candidate):
            return candidate
    return None


def _extract_batch_from_lines(lines: list[str]) -> str | None:
    for index, line in enumerate(lines):
        if not _has_batch_label(line):
            continue

        for match in re.finditer(
            r"(?:LOT(?:\s*NO\.?)?|BATCH\s*(?:AI|NO\.?)?|B\.?\s*NO\.?)"
            r"\s*(?:\(\s*10\s*\))?\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-]{2,})",
            line,
        ):
            candidate = match.group(1)
            if _is_valid_batch_candidate(candidate):
                return candidate

        if index + 1 < len(lines):
            candidate = lines[index + 1].strip()
            if re.fullmatch(r"[A-Z0-9][A-Z0-9\-]{2,}", candidate) and _is_valid_batch_candidate(candidate):
                return candidate

    return None


def _has_batch_label(line: str) -> bool:
    return bool(re.search(r"(?:BATCH\s*(?:AI|NO\.?)?|LOT(?:\s*NO\.?)?|B\.?\s*NO\.?)", line))


def _is_valid_batch_candidate(value: str) -> bool:
    invalid = {
        "AI",
        "BARCODE",
        "BATCH",
        "CATEGORY",
        "DATE",
        "EXPIRY",
        "GTIN",
        "NUMBER",
        "PRODUCT",
        "VERSION",
    }
    return value not in invalid and not value.isdigit()


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _month_boundary_day(year: int, month: int, context: str) -> int:
    if context == "expiry":
        return calendar.monthrange(year, month)[1]
    return 1
