from __future__ import annotations

import importlib
import json
from pathlib import Path
from types import ModuleType

import pandas as pd
import streamlit as st



def _load_audit_logger() -> ModuleType:
    module = importlib.import_module("modules.audit_logger")
    required_names = (
        "fetch_audit_events",
        "fetch_scan",
        "fetch_scans",
        "init_db",
        "update_supervisor_review",
    )
    if not all(hasattr(module, name) for name in required_names):
        importlib.invalidate_caches()
        module = importlib.reload(module)
    missing_names = [name for name in required_names if not hasattr(module, name)]
    if missing_names:
        raise ImportError(
            "modules.audit_logger is missing expected helpers: " + ", ".join(missing_names)
        )
    return module


audit_logger = _load_audit_logger()


REVIEWABLE_STATUSES = {"Pending"}


def main() -> None:
    st.set_page_config(page_title="Supervisor Review", layout="wide")
    audit_logger.init_db()
    st.title("Supervisor Review")
    st.caption("Approve or reject exception cases before inventory acceptance.")

    scans = audit_logger.fetch_scans(limit=1000)
    if not scans:
        st.info("No scan records yet.")
        return

    df = prepare_review_frame(scans)
    render_queue_metrics(df)

    pending = df[df["review_status"].isin(REVIEWABLE_STATUSES)].copy()
    if pending.empty:
        st.success("No pending review items.")
        render_recent_reviews(df)
        return

    left, right = st.columns([1.05, 1.45])
    with left:
        selected_scan_id = render_pending_queue(pending)
    with right:
        record = audit_logger.fetch_scan(selected_scan_id)
        if record:
            render_review_detail(record)


def prepare_review_frame(scans: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(scans)
    df["timestamp_utc"] = pd.to_datetime(df["timestamp"], errors="coerce", utc=True)
    df["timestamp_local"] = df["timestamp_utc"].dt.tz_convert("Asia/Kolkata")
    df["display_timestamp"] = df["timestamp_local"].dt.strftime("%d %b %Y, %H:%M")
    for column, fallback in {
        "decision": "UNKNOWN",
        "risk_level": "UNKNOWN",
        "review_status": "Unknown",
        "gtin": "N/A",
        "sku_name": "Unknown SKU",
        "parsed_expiry": "N/A",
        "barcode_type": "NONE",
        "extraction_source": "UNKNOWN",
        "reason": "No reason recorded",
        "supervisor_id": "",
        "supervisor_action": "",
    }.items():
        if column not in df.columns:
            df[column] = fallback
        else:
            df[column] = df[column].fillna(fallback)
    return df.sort_values("timestamp_utc", ascending=False)


def render_queue_metrics(df: pd.DataFrame) -> None:
    pending = int((df["review_status"] == "Pending").sum())
    approved = int((df["review_status"] == "Approved").sum())
    rejected = int((df["review_status"] == "Rejected").sum())
    high_risk_pending = int(
        ((df["review_status"] == "Pending") & (df["risk_level"] == "HIGH")).sum()
    )

    cols = st.columns(4)
    cols[0].metric("Pending review", pending)
    cols[1].metric("High-risk pending", high_risk_pending)
    cols[2].metric("Approved by supervisor", approved)
    cols[3].metric("Rejected by supervisor", rejected)


def render_pending_queue(pending: pd.DataFrame) -> str:
    st.subheader("Pending Queue")
    table_cols = [
        "display_timestamp",
        "scan_id",
        "decision",
        "risk_level",
        "barcode_type",
        "gtin",
        "sku_name",
        "parsed_expiry",
        "extraction_source",
    ]
    st.dataframe(
        pending[table_cols].rename(
            columns={
                "display_timestamp": "Time",
                "scan_id": "Scan ID",
                "decision": "Decision",
                "risk_level": "Risk",
                "barcode_type": "Barcode",
                "gtin": "GTIN",
                "sku_name": "SKU",
                "parsed_expiry": "Expiry",
                "extraction_source": "Source",
            }
        ),
        hide_index=True,
        use_container_width=True,
    )

    labels = [
        f"{row.scan_id} | {row.decision} | {row.sku_name} | {row.gtin}"
        for row in pending.itertuples()
    ]
    selected_label = st.selectbox("Select item", labels)
    return selected_label.split(" | ", 1)[0]


def render_review_detail(record: dict) -> None:
    st.subheader(record["scan_id"])
    st.write(record.get("reason") or "")

    render_evidence(record)
    render_locked_inventory(record)
    render_action_form(record)
    render_review_timeline(record["scan_id"])


def render_evidence(record: dict) -> None:
    image_col, processed_col = st.columns(2)
    image_path = Path(record.get("image_path") or "")
    processed_path = Path(record.get("processed_image_path") or "")
    if image_path.exists():
        image_col.image(str(image_path), caption="Original upload", use_container_width=True)
    else:
        image_col.info("Original image not found.")
    if processed_path.exists():
        processed_col.image(str(processed_path), caption="Processed evidence", use_container_width=True)
    else:
        processed_col.info("Processed image not found.")

    metrics = st.columns(6)
    metrics[0].metric("Decision", record.get("decision") or "N/A")
    metrics[1].metric("Risk", record.get("risk_level") or "N/A")
    metrics[2].metric("Review", record.get("review_status") or "N/A")
    metrics[3].metric("Barcode", record.get("barcode_type") or "N/A")
    metrics[4].metric("Source", record.get("extraction_source") or "N/A")
    metrics[5].metric("OCR", f"{record.get('ocr_confidence') or 0:.2f}")


def render_locked_inventory(record: dict) -> None:
    st.subheader("Locked Inventory Entry")
    fields = st.columns(5)
    fields[0].text_input("GTIN", value=record.get("gtin") or "Not confirmed", disabled=True)
    fields[1].text_input("SKU", value=record.get("sku_name") or "Unknown SKU", disabled=True)
    fields[2].text_input("Batch", value=record.get("parsed_batch") or "Not confirmed", disabled=True)
    fields[3].text_input(
        "Expiry",
        value=(record.get("parsed_expiry") or "Not confirmed") + " (locked)",
        disabled=True,
    )
    fields[4].text_input(
        "Manual Entry",
        value=record.get("manual_entry_status") or "LOCKED",
        disabled=True,
    )

    with st.expander("OCR text"):
        st.text_area("Raw OCR text", value=record.get("raw_ocr_text") or "", height=140)

    with st.expander("Full extraction evidence"):
        try:
            st.json(json.loads(record.get("extraction_json") or "{}"))
        except json.JSONDecodeError:
            st.code(record.get("extraction_json") or "")


def render_action_form(record: dict) -> None:
    st.subheader("Supervisor Action")
    if record.get("review_status") != "Pending":
        st.info(
            f"This item is already {record.get('review_status')}. "
            f"Action: {record.get('supervisor_action') or 'N/A'}"
        )
        return

    with st.form(f"review_{record['scan_id']}"):
        supervisor_id = st.text_input("Supervisor ID", value="supervisor-001")
        action = st.radio(
            "Action",
            ["Approve inwarding", "Reject inwarding"],
            horizontal=True,
        )
        reason = st.text_area(
            "Review reason",
            placeholder="Record what was checked before approval/rejection.",
            height=100,
        )
        submitted = st.form_submit_button("Submit supervisor decision", type="primary")

    if not submitted:
        return

    if not supervisor_id.strip():
        st.error("Supervisor ID is required.")
        return
    if not reason.strip():
        st.error("Review reason is required.")
        return

    action_code = "APPROVE_INWARD" if action == "Approve inwarding" else "REJECT_INWARD"
    audit_logger.update_supervisor_review(record["scan_id"], action_code, supervisor_id, reason)
    st.success("Supervisor decision saved.")
    st.rerun()


def render_review_timeline(scan_id: str) -> None:
    st.subheader("Review Timeline")
    events = audit_logger.fetch_audit_events(scan_id)
    if not events:
        st.info("No audit events recorded.")
        return

    event_df = pd.DataFrame(events)
    event_df["timestamp_utc"] = pd.to_datetime(event_df["timestamp"], errors="coerce", utc=True)
    event_df["display_timestamp"] = event_df["timestamp_utc"].dt.tz_convert("Asia/Kolkata").dt.strftime(
        "%d %b %Y, %H:%M"
    )
    st.dataframe(
        event_df[["display_timestamp", "event_type", "event_text"]].rename(
            columns={
                "display_timestamp": "Time",
                "event_type": "Event",
                "event_text": "Details",
            }
        ),
        hide_index=True,
        use_container_width=True,
    )


def render_recent_reviews(df: pd.DataFrame) -> None:
    reviewed = df[df["review_status"].isin({"Approved", "Rejected"})].copy()
    if reviewed.empty:
        return
    st.subheader("Recent Supervisor Decisions")
    st.dataframe(
        reviewed[
            [
                "display_timestamp",
                "scan_id",
                "review_status",
                "supervisor_id",
                "supervisor_action",
                "gtin",
                "sku_name",
                "reason",
            ]
        ].rename(
            columns={
                "display_timestamp": "Time",
                "scan_id": "Scan ID",
                "review_status": "Review",
                "supervisor_id": "Supervisor",
                "supervisor_action": "Action",
                "gtin": "GTIN",
                "sku_name": "SKU",
                "reason": "Reason",
            }
        ),
        hide_index=True,
        use_container_width=True,
    )


if __name__ == "__main__":
    main()
