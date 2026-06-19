from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from modules.audit_logger import fetch_scans, init_db


def main() -> None:
    st.set_page_config(page_title="Audit Trail", layout="wide")
    init_db()
    st.title("Audit Trail")

    scans = fetch_scans(limit=1000)
    if not scans:
        st.info("No audit records yet.")
        return

    df = pd.DataFrame(scans)
    decisions = ["All"] + sorted(value for value in df["decision"].dropna().unique())
    selected_decision = st.selectbox("Decision filter", decisions)
    if selected_decision != "All":
        df = df[df["decision"] == selected_decision]

    display_cols = [
        "timestamp",
        "scan_id",
        "decision",
        "risk_level",
        "operator_id",
        "location",
        "gtin",
        "sku_name",
        "category",
        "parsed_expiry",
        "parsed_batch",
        "processing_mode",
        "extraction_source",
        "manual_entry_status",
        "review_status",
        "supervisor_id",
        "supervisor_action",
        "reviewed_at",
        "reason",
    ]
    st.dataframe(df[display_cols], use_container_width=True, hide_index=True)

    selected_scan_id = st.selectbox("Inspect scan", df["scan_id"].tolist())
    record = next(scan for scan in scans if scan["scan_id"] == selected_scan_id)
    render_record(record)


def render_record(record: dict) -> None:
    st.subheader(record["scan_id"])
    st.write(record["reason"])

    col_a, col_b = st.columns(2)
    image_path = Path(record["image_path"] or "")
    processed_path = Path(record["processed_image_path"] or "")
    if image_path.exists():
        col_a.image(str(image_path), caption="Original upload", use_container_width=True)
    if processed_path.exists():
        col_b.image(str(processed_path), caption="Processed image", use_container_width=True)

    detail_cols = st.columns(6)
    detail_cols[0].metric("Decision", record["decision"])
    detail_cols[1].metric("Risk", record["risk_level"])
    detail_cols[2].metric("Expiry", record["parsed_expiry"] or "N/A")
    detail_cols[3].metric("OCR confidence", f"{record['ocr_confidence'] or 0:.2f}")
    detail_cols[4].metric("Source", record.get("extraction_source") or "N/A")
    detail_cols[5].metric("Review", record.get("review_status") or "N/A")

    if record.get("supervisor_action"):
        review_cols = st.columns(3)
        review_cols[0].metric("Supervisor", record.get("supervisor_id") or "N/A")
        review_cols[1].metric("Action", record.get("supervisor_action") or "N/A")
        review_cols[2].metric("Reviewed At", record.get("reviewed_at") or "N/A")

    st.subheader("Inventory Entry Control")
    entry_cols = st.columns(4)
    entry_cols[0].text_input("GTIN", value=record.get("gtin") or "Not confirmed", disabled=True)
    entry_cols[1].text_input("Batch", value=record.get("parsed_batch") or "Not confirmed", disabled=True)
    entry_cols[2].text_input(
        "Expiry Date",
        value=(record.get("parsed_expiry") or "Not confirmed") + " (locked)",
        disabled=True,
    )
    entry_cols[3].text_input(
        "Manual Entry",
        value=record.get("manual_entry_status") or "LOCKED",
        disabled=True,
    )

    st.text_area("OCR text", value=record["raw_ocr_text"] or "", height=120)
    with st.expander("Stored extraction JSON"):
        try:
            st.json(json.loads(record["extraction_json"] or "{}"))
        except json.JSONDecodeError:
            st.code(record["extraction_json"] or "")


if __name__ == "__main__":
    main()
