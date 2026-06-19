from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .sku_lookup import DEFAULT_SKU_MASTER, load_sku_master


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
