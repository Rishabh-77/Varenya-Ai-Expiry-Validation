from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from .sku_lookup import DEFAULT_SKU_MASTER, find_sku, load_sku_master, normalize_gtin


ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = ROOT_DIR / "database" / "varenya.db"


def init_db(db_path: str | Path | None = None) -> Path:
    path = Path(db_path) if db_path else DEFAULT_DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sku_master (
                gtin TEXT PRIMARY KEY,
                sku_name TEXT NOT NULL,
                category TEXT NOT NULL,
                min_shelf_life_days INTEGER NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS scans (
                scan_id TEXT PRIMARY KEY,
                timestamp TEXT NOT NULL,
                operator_id TEXT,
                location TEXT,
                image_path TEXT,
                processed_image_path TEXT,
                raw_ocr_text TEXT,
                ocr_confidence REAL,
                ocr_engine TEXT,
                barcode_payload TEXT,
                barcode_type TEXT,
                gtin TEXT,
                parsed_expiry TEXT,
                parsed_mfg_date TEXT,
                parsed_batch TEXT,
                sku_name TEXT,
                category TEXT,
                min_shelf_life_days INTEGER,
                remaining_shelf_life_days INTEGER,
                decision TEXT,
                reason TEXT,
                risk_level TEXT,
                processing_mode TEXT,
                extraction_source TEXT,
                manual_entry_status TEXT,
                review_status TEXT,
                supervisor_id TEXT,
                supervisor_action TEXT,
                supervisor_reason TEXT,
                reviewed_at TEXT,
                manual_correction_json TEXT,
                manual_corrected_by TEXT,
                manual_correction_reason TEXT,
                manual_corrected_at TEXT,
                extraction_json TEXT
            )
            """
        )
        _ensure_column(conn, "scans", "processing_mode", "TEXT")
        _ensure_column(conn, "scans", "extraction_source", "TEXT")
        _ensure_column(conn, "scans", "manual_entry_status", "TEXT")
        _ensure_column(conn, "scans", "review_status", "TEXT")
        _ensure_column(conn, "scans", "supervisor_id", "TEXT")
        _ensure_column(conn, "scans", "supervisor_action", "TEXT")
        _ensure_column(conn, "scans", "supervisor_reason", "TEXT")
        _ensure_column(conn, "scans", "reviewed_at", "TEXT")
        _ensure_column(conn, "scans", "manual_correction_json", "TEXT")
        _ensure_column(conn, "scans", "manual_corrected_by", "TEXT")
        _ensure_column(conn, "scans", "manual_correction_reason", "TEXT")
        _ensure_column(conn, "scans", "manual_corrected_at", "TEXT")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                scan_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                event_text TEXT NOT NULL,
                timestamp TEXT NOT NULL
            )
            """
        )
        conn.commit()
    seed_sku_master(path)
    return path


def seed_sku_master(
    db_path: str | Path | None = None, sku_master_path: str | Path | None = None
) -> None:
    path = Path(db_path) if db_path else DEFAULT_DB_PATH
    sku_path = Path(sku_master_path) if sku_master_path else DEFAULT_SKU_MASTER
    records = load_sku_master(sku_path)
    if not records:
        return

    with closing(sqlite3.connect(path)) as conn:
        conn.executemany(
            """
            INSERT OR REPLACE INTO sku_master
            (gtin, sku_name, category, min_shelf_life_days)
            VALUES (:gtin, :sku_name, :category, :min_shelf_life_days)
            """,
            records,
        )
        conn.commit()


def log_scan(record: dict[str, Any], db_path: str | Path | None = None) -> None:
    path = init_db(db_path)
    timestamp = record.get("timestamp") or datetime.now(timezone.utc).isoformat()
    row = {
        "scan_id": record["scan_id"],
        "timestamp": timestamp,
        "operator_id": record.get("operator_id"),
        "location": record.get("location"),
        "image_path": record.get("image_path"),
        "processed_image_path": record.get("processed_image_path"),
        "raw_ocr_text": record.get("raw_ocr_text"),
        "ocr_confidence": record.get("ocr_confidence"),
        "ocr_engine": record.get("ocr_engine"),
        "barcode_payload": record.get("barcode_payload"),
        "barcode_type": record.get("barcode_type"),
        "gtin": record.get("gtin"),
        "parsed_expiry": record.get("parsed_expiry"),
        "parsed_mfg_date": record.get("parsed_mfg_date"),
        "parsed_batch": record.get("parsed_batch"),
        "sku_name": record.get("sku_name"),
        "category": record.get("category"),
        "min_shelf_life_days": record.get("min_shelf_life_days"),
        "remaining_shelf_life_days": record.get("remaining_shelf_life_days"),
        "decision": record.get("decision"),
        "reason": record.get("reason"),
        "risk_level": record.get("risk_level"),
        "processing_mode": record.get("processing_mode"),
        "extraction_source": record.get("extraction_source"),
        "manual_entry_status": record.get("manual_entry_status"),
        "review_status": record.get("review_status", _default_review_status(record.get("decision"))),
        "supervisor_id": record.get("supervisor_id"),
        "supervisor_action": record.get("supervisor_action"),
        "supervisor_reason": record.get("supervisor_reason"),
        "reviewed_at": record.get("reviewed_at"),
        "extraction_json": json.dumps(record.get("extraction_json", {}), sort_keys=True),
    }

    with closing(sqlite3.connect(path)) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO scans (
                scan_id, timestamp, operator_id, location, image_path, processed_image_path,
                raw_ocr_text, ocr_confidence, ocr_engine, barcode_payload, barcode_type,
                gtin, parsed_expiry, parsed_mfg_date, parsed_batch, sku_name, category,
                min_shelf_life_days, remaining_shelf_life_days, decision, reason,
                risk_level, processing_mode, extraction_source, manual_entry_status,
                review_status, supervisor_id, supervisor_action, supervisor_reason,
                reviewed_at, extraction_json
            )
            VALUES (
                :scan_id, :timestamp, :operator_id, :location, :image_path, :processed_image_path,
                :raw_ocr_text, :ocr_confidence, :ocr_engine, :barcode_payload, :barcode_type,
                :gtin, :parsed_expiry, :parsed_mfg_date, :parsed_batch, :sku_name, :category,
                :min_shelf_life_days, :remaining_shelf_life_days, :decision, :reason,
                :risk_level, :processing_mode, :extraction_source, :manual_entry_status,
                :review_status, :supervisor_id, :supervisor_action, :supervisor_reason,
                :reviewed_at, :extraction_json
            )
            """,
            row,
        )
        conn.execute(
            """
            INSERT INTO audit_events (scan_id, event_type, event_text, timestamp)
            VALUES (?, ?, ?, ?)
            """,
            (
                record["scan_id"],
                "DECISION_RECORDED",
                f"{record.get('decision')}: {record.get('reason')}",
                timestamp,
            ),
        )
        conn.commit()


def fetch_scans(limit: int = 500, db_path: str | Path | None = None) -> list[dict[str, Any]]:
    path = init_db(db_path)
    with closing(sqlite3.connect(path)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM scans ORDER BY timestamp DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(row) for row in rows]


def fetch_scan(scan_id: str, db_path: str | Path | None = None) -> dict[str, Any] | None:
    path = init_db(db_path)
    with closing(sqlite3.connect(path)) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM scans WHERE scan_id = ?", (scan_id,)).fetchone()
    return dict(row) if row else None


def fetch_audit_events(scan_id: str, db_path: str | Path | None = None) -> list[dict[str, Any]]:
    path = init_db(db_path)
    with closing(sqlite3.connect(path)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT event_id, scan_id, event_type, event_text, timestamp
            FROM audit_events
            WHERE scan_id = ?
            ORDER BY timestamp ASC, event_id ASC
            """,
            (scan_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def apply_supervisor_correction(
    scan_id: str,
    supervisor_id: str,
    corrections: dict[str, Any],
    reason: str,
    db_path: str | Path | None = None,
) -> None:
    supervisor_id = supervisor_id.strip()
    reason = reason.strip()
    if not supervisor_id:
        raise ValueError("Supervisor ID is required.")
    if not reason:
        raise ValueError("Correction reason is required.")

    normalized = _normalize_supervisor_corrections(corrections)
    if not normalized:
        raise ValueError("Enter at least one correction before saving.")

    path = init_db(db_path)
    existing = fetch_scan(scan_id, path)
    if not existing:
        raise ValueError(f"Scan not found: {scan_id}")
    if existing.get("review_status") != "Pending":
        raise ValueError("Only pending review cases can be corrected.")

    corrected_at = datetime.now(timezone.utc).isoformat()
    row_updates = _build_correction_row_updates(existing, normalized)
    extraction_json = _apply_correction_to_extraction_json(
        existing.get("extraction_json"),
        normalized,
        row_updates,
        supervisor_id,
        reason,
        corrected_at,
    )
    row_updates.update(
        {
            "manual_entry_status": "LOCKED_SUPERVISOR_CORRECTED",
            "extraction_source": "SUPERVISOR_CORRECTION",
            "manual_correction_json": json.dumps(normalized, sort_keys=True),
            "manual_corrected_by": supervisor_id,
            "manual_correction_reason": reason,
            "manual_corrected_at": corrected_at,
            "extraction_json": json.dumps(extraction_json, sort_keys=True),
        }
    )

    assignments = ", ".join(f"{column} = ?" for column in row_updates)
    values = list(row_updates.values()) + [scan_id]
    event_text = (
        f"Supervisor corrected {', '.join(sorted(normalized.keys()))}: {reason}"
    )
    with closing(sqlite3.connect(path)) as conn:
        conn.execute(f"UPDATE scans SET {assignments} WHERE scan_id = ?", values)
        conn.execute(
            """
            INSERT INTO audit_events (scan_id, event_type, event_text, timestamp)
            VALUES (?, ?, ?, ?)
            """,
            (scan_id, "SUPERVISOR_CORRECTION", event_text, corrected_at),
        )
        conn.commit()


def update_supervisor_review(
    scan_id: str,
    action: str,
    supervisor_id: str,
    reason: str,
    db_path: str | Path | None = None,
) -> None:
    if action not in {"APPROVE_INWARD", "REJECT_INWARD"}:
        raise ValueError("Unsupported supervisor action.")

    path = init_db(db_path)
    existing = fetch_scan(scan_id, path)
    if not existing:
        raise ValueError(f"Scan not found: {scan_id}")
    if action == "APPROVE_INWARD" and not existing.get("parsed_expiry"):
        raise ValueError("Expiry must be confirmed before approving inwarding.")

    reviewed_at = datetime.now(timezone.utc).isoformat()
    review_status = "Approved" if action == "APPROVE_INWARD" else "Rejected"
    decision = "ACCEPT" if action == "APPROVE_INWARD" else "REJECT"
    risk_level = "LOW" if action == "APPROVE_INWARD" else "HIGH"
    manual_entry_status = "LOCKED_SUPERVISOR_APPROVED" if action == "APPROVE_INWARD" else "LOCKED_REJECTED"
    action_text = "Supervisor approved inwarding" if action == "APPROVE_INWARD" else "Supervisor rejected inwarding"
    updated_reason = f"{action_text}: {reason.strip()}"

    with closing(sqlite3.connect(path)) as conn:
        updated = conn.execute(
            """
            UPDATE scans
            SET review_status = ?,
                supervisor_id = ?,
                supervisor_action = ?,
                supervisor_reason = ?,
                reviewed_at = ?,
                decision = ?,
                risk_level = ?,
                reason = ?,
                manual_entry_status = ?
            WHERE scan_id = ?
            """,
            (
                review_status,
                supervisor_id.strip(),
                action,
                reason.strip(),
                reviewed_at,
                decision,
                risk_level,
                updated_reason,
                manual_entry_status,
                scan_id,
            ),
        ).rowcount
        if updated == 0:
            raise ValueError(f"Scan not found: {scan_id}")
        conn.execute(
            """
            INSERT INTO audit_events (scan_id, event_type, event_text, timestamp)
            VALUES (?, ?, ?, ?)
            """,
            (scan_id, action, updated_reason, reviewed_at),
        )
        conn.commit()


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    columns = [row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()]
    if column not in columns:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def _normalize_supervisor_corrections(corrections: dict[str, Any]) -> dict[str, Any]:
    normalized: dict[str, Any] = {}

    expiry_date = str(corrections.get("expiry_date") or "").strip()
    if expiry_date:
        normalized["expiry_date"] = _parse_iso_date(expiry_date).isoformat()

    mfg_date = str(corrections.get("mfg_date") or "").strip()
    if mfg_date:
        normalized["mfg_date"] = _parse_iso_date(mfg_date).isoformat()

    batch = str(corrections.get("batch") or "").strip()
    if batch:
        normalized["batch"] = batch

    gtin = normalize_gtin(corrections.get("gtin"))
    if gtin:
        normalized["gtin"] = gtin

    sku_name = str(corrections.get("sku_name") or "").strip()
    if sku_name:
        normalized["sku_name"] = sku_name

    category = str(corrections.get("category") or "").strip()
    if category:
        normalized["category"] = category

    threshold = corrections.get("min_shelf_life_days")
    if threshold not in {None, ""}:
        try:
            threshold_int = int(threshold)
        except (TypeError, ValueError) as exc:
            raise ValueError("Minimum shelf-life days must be a number.") from exc
        if threshold_int < 0:
            raise ValueError("Minimum shelf-life days cannot be negative.")
        normalized["min_shelf_life_days"] = threshold_int

    return normalized


def _build_correction_row_updates(
    existing: dict[str, Any], normalized: dict[str, Any]
) -> dict[str, Any]:
    updates: dict[str, Any] = {}
    if "expiry_date" in normalized:
        updates["parsed_expiry"] = normalized["expiry_date"]
        updates["remaining_shelf_life_days"] = _remaining_days(normalized["expiry_date"])
    if "mfg_date" in normalized:
        updates["parsed_mfg_date"] = normalized["mfg_date"]
    if "batch" in normalized:
        updates["parsed_batch"] = normalized["batch"]
    if "gtin" in normalized:
        updates["gtin"] = normalized["gtin"]

    sku = find_sku(updates.get("gtin") or existing.get("gtin"))
    if sku:
        updates["sku_name"] = sku["sku_name"]
        updates["category"] = sku["category"]
        updates["min_shelf_life_days"] = sku["min_shelf_life_days"]
    else:
        if "sku_name" in normalized:
            updates["sku_name"] = normalized["sku_name"]
        if "category" in normalized:
            updates["category"] = normalized["category"]
        if "min_shelf_life_days" in normalized:
            updates["min_shelf_life_days"] = normalized["min_shelf_life_days"]

    return updates


def _apply_correction_to_extraction_json(
    raw_extraction_json: str | None,
    normalized: dict[str, Any],
    row_updates: dict[str, Any],
    supervisor_id: str,
    reason: str,
    corrected_at: str,
) -> dict[str, Any]:
    try:
        payload = json.loads(raw_extraction_json or "{}")
    except json.JSONDecodeError:
        payload = {}

    extracted = payload.setdefault("extracted", {})
    parsed = payload.setdefault("parsed", {})
    validation = payload.setdefault("validation", {})

    if "gtin" in row_updates:
        extracted["gtin"] = row_updates["gtin"]
    if "parsed_expiry" in row_updates:
        extracted["expiry_date"] = row_updates["parsed_expiry"]
        extracted["final_expiry"] = row_updates["parsed_expiry"]
        extracted["date_source"] = "supervisor_manual_correction"
        parsed["expiry_date"] = row_updates["parsed_expiry"]
        parsed["date_source"] = "supervisor_manual_correction"
        validation["remaining_shelf_life_days"] = row_updates.get(
            "remaining_shelf_life_days"
        )
    if "parsed_mfg_date" in row_updates:
        extracted["mfg_date"] = row_updates["parsed_mfg_date"]
        parsed["mfg_date"] = row_updates["parsed_mfg_date"]
    if "parsed_batch" in row_updates:
        extracted["batch"] = row_updates["parsed_batch"]
        parsed["batch"] = row_updates["parsed_batch"]

    if any(key in row_updates for key in {"sku_name", "category", "min_shelf_life_days"}):
        payload["sku"] = {
            "gtin": row_updates.get("gtin") or extracted.get("gtin"),
            "sku_name": row_updates.get("sku_name"),
            "category": row_updates.get("category"),
            "min_shelf_life_days": row_updates.get("min_shelf_life_days"),
        }

    extracted["source"] = "SUPERVISOR_CORRECTION"
    extracted["extraction_source"] = "SUPERVISOR_CORRECTION"
    extracted["manual_entry_locked"] = True
    extracted["manual_entry_status"] = "LOCKED_SUPERVISOR_CORRECTED"
    extracted["supervisor_review_required"] = True
    extracted["supervisor_correction_applied"] = True

    payload["supervisor_correction"] = {
        "corrected_by": supervisor_id,
        "corrected_at": corrected_at,
        "reason": reason,
        "fields": normalized,
    }
    return payload


def _parse_iso_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("Expiry date must use YYYY-MM-DD format.") from exc


def _remaining_days(expiry_date: str) -> int:
    return (_parse_iso_date(expiry_date) - datetime.now(timezone.utc).date()).days


def _default_review_status(decision: str | None) -> str:
    if decision in {"ACCEPT", "REJECT"}:
        return "Closed"
    return "Pending"


def summary_metrics(db_path: str | Path | None = None) -> dict[str, Any]:
    scans = fetch_scans(db_path=db_path)
    total = len(scans)
    decisions = {
        "ACCEPT": 0,
        "REJECT": 0,
        "QUARANTINE": 0,
        "BLOCK": 0,
        "SUPERVISOR REVIEW": 0,
    }
    confidence_values = []
    image_evidence_count = 0
    pending_review_count = 0
    for scan in scans:
        if scan.get("decision") in decisions:
            decisions[scan["decision"]] += 1
        if scan.get("ocr_confidence") is not None:
            confidence_values.append(float(scan["ocr_confidence"]))
        if scan.get("image_path") and scan.get("processed_image_path"):
            image_evidence_count += 1
        if scan.get("review_status") == "Pending":
            pending_review_count += 1

    risk_events = sum(
        decisions[key] for key in ["REJECT", "QUARANTINE", "BLOCK", "SUPERVISOR REVIEW"]
    )
    return {
        "total_scans": total,
        "decision_counts": decisions,
        "manual_entries_prevented": total,
        "potential_errors_blocked": risk_events,
        "audit_coverage_percent": (image_evidence_count / total * 100 if total else 0.0),
        "pending_review_count": pending_review_count,
        "average_ocr_confidence": (
            sum(confidence_values) / len(confidence_values) if confidence_values else 0.0
        ),
    }
