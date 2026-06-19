from __future__ import annotations

import csv
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_SKU_MASTER = ROOT_DIR / "data" / "sku_master.csv"


def load_sku_master(path: str | Path | None = None) -> list[dict[str, Any]]:
    sku_path = Path(path) if path else DEFAULT_SKU_MASTER
    if not sku_path.exists():
        return []

    records: list[dict[str, Any]] = []
    with sku_path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            records.append(
                {
                    "gtin": normalize_gtin(row.get("gtin")),
                    "sku_name": row.get("sku_name", ""),
                    "category": row.get("category", ""),
                    "min_shelf_life_days": int(row.get("min_shelf_life_days") or 0),
                    "barcode_type": row.get("barcode_type", ""),
                    "pack_level": row.get("pack_level", ""),
                    "units_per_case": _parse_optional_int(row.get("units_per_case")),
                    "parent_gtin": normalize_gtin(row.get("parent_gtin")),
                }
            )
    return records


def find_sku(gtin: str | None, path: str | Path | None = None) -> dict[str, Any] | None:
    normalized = normalize_gtin(gtin)
    if not normalized:
        return None

    for record in load_sku_master(path):
        if record["gtin"] == normalized:
            return record
    return None


def normalize_gtin(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = "".join(ch for ch in str(value).strip() if ch.isdigit())
    return cleaned or None


def _parse_optional_int(value: str | int | None) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
