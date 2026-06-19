from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from modules.audit_logger import fetch_audit_events, fetch_scans, init_db
from modules.branding import (
    LOGO_PATH,
    inject_brand_styles,
    page_title,
    render_sidebar_brand,
)


def main() -> None:
    st.set_page_config(page_title=page_title("Audit Trail"), page_icon=str(LOGO_PATH), layout="wide")
    init_db()
    inject_brand_styles()
    inject_audit_styles()
    render_sidebar_brand()

    st.title("Audit Trail")
    st.caption("Evidence-backed history of every inwarding decision and supervisor action.")

    scans = fetch_scans(limit=1000)
    if not scans:
        st.info("No audit records yet.")
        return

    df = prepare_audit_frame(scans)
    render_audit_metrics(df)
    filtered = render_filters(df)

    if filtered.empty:
        st.warning("No audit records match the selected filters.")
        return

    selected_scan_id = render_audit_log(filtered)
    st.divider()

    record = next((scan for scan in scans if scan["scan_id"] == selected_scan_id), None)
    if record:
        render_record(record)


def prepare_audit_frame(scans: list[dict[str, Any]]) -> pd.DataFrame:
    df = pd.DataFrame(scans)
    df["timestamp_utc"] = pd.to_datetime(df["timestamp"], errors="coerce", utc=True)
    df["timestamp_local"] = df["timestamp_utc"].dt.tz_convert("Asia/Kolkata")
    df["display_timestamp"] = df["timestamp_local"].dt.strftime("%d %b, %H:%M")

    for column, fallback in {
        "scan_id": "",
        "decision": "UNKNOWN",
        "risk_level": "UNKNOWN",
        "operator_id": "N/A",
        "location": "N/A",
        "gtin": "N/A",
        "sku_name": "Unknown SKU",
        "category": "N/A",
        "parsed_expiry": "N/A",
        "parsed_batch": "N/A",
        "barcode_type": "NONE",
        "extraction_source": "UNKNOWN",
        "manual_entry_status": "LOCKED",
        "review_status": "Unknown",
        "reason": "No reason recorded",
        "ocr_confidence": 0.0,
        "image_path": "",
        "processed_image_path": "",
    }.items():
        if column not in df.columns:
            df[column] = fallback
        else:
            df[column] = df[column].fillna(fallback)

    df["audit_id"] = df["scan_id"].map(_audit_id)
    df["reason_short"] = df["reason"].map(lambda value: _short(str(value), 120))
    df["evidence_status"] = df.apply(_evidence_status, axis=1)
    df["ocr_confidence_display"] = df["ocr_confidence"].map(lambda value: f"{float(value or 0):.2f}")
    return df.sort_values("timestamp_utc", ascending=False)


def render_audit_metrics(df: pd.DataFrame) -> None:
    total = len(df)
    exceptions = int(df["decision"].ne("ACCEPT").sum())
    pending = int(df["review_status"].eq("Pending").sum())
    corrected = int(df["manual_entry_status"].eq("LOCKED_SUPERVISOR_CORRECTED").sum())
    high_risk = int(df["risk_level"].eq("HIGH").sum())
    evidence_ok = int(df["evidence_status"].eq("Complete").sum())

    cols = st.columns(6)
    cols[0].metric("Total records", total)
    cols[1].metric("Exceptions", exceptions)
    cols[2].metric("Pending review", pending)
    cols[3].metric("Supervisor corrected", corrected)
    cols[4].metric("High risk", high_risk)
    cols[5].metric("Evidence coverage", f"{(evidence_ok / total * 100):.0f}%")


def render_filters(df: pd.DataFrame) -> pd.DataFrame:
    with st.expander("Filters", expanded=True):
        search_col, decision_col, risk_col, review_col = st.columns([1.35, 1, 1, 1])
        search = search_col.text_input(
            "Search",
            placeholder="Audit ID, scan ID, GTIN, SKU, barcode payload, reason...",
        ).strip()
        decisions = decision_col.multiselect(
            "Decision",
            sorted(df["decision"].dropna().unique()),
        )
        risks = risk_col.multiselect(
            "Risk",
            sorted(df["risk_level"].dropna().unique()),
        )
        reviews = review_col.multiselect(
            "Review",
            sorted(df["review_status"].dropna().unique()),
        )

        extra_col_1, extra_col_2, extra_col_3 = st.columns(3)
        barcode_types = extra_col_1.multiselect(
            "Barcode Type",
            sorted(df["barcode_type"].dropna().unique()),
        )
        sources = extra_col_2.multiselect(
            "Evidence Source",
            sorted(df["extraction_source"].dropna().unique()),
        )
        exceptions_only = extra_col_3.toggle("Show exceptions only")

    filtered = df.copy()
    if search:
        search_text = search.lower()
        searchable = [
            "audit_id",
            "scan_id",
            "gtin",
            "sku_name",
            "category",
            "barcode_type",
            "extraction_source",
            "reason",
            "raw_ocr_text",
            "barcode_payload",
        ]
        mask = pd.Series(False, index=filtered.index)
        for column in searchable:
            if column in filtered.columns:
                mask |= filtered[column].astype(str).str.lower().str.contains(
                    search_text, regex=False, na=False
                )
        filtered = filtered[mask]
    if decisions:
        filtered = filtered[filtered["decision"].isin(decisions)]
    if risks:
        filtered = filtered[filtered["risk_level"].isin(risks)]
    if reviews:
        filtered = filtered[filtered["review_status"].isin(reviews)]
    if barcode_types:
        filtered = filtered[filtered["barcode_type"].isin(barcode_types)]
    if sources:
        filtered = filtered[filtered["extraction_source"].isin(sources)]
    if exceptions_only:
        filtered = filtered[filtered["decision"] != "ACCEPT"]

    st.caption(f"Showing {len(filtered)} of {len(df)} audit records")
    return filtered


def render_audit_log(df: pd.DataFrame) -> str:
    st.subheader("Audit Log")
    table = df[
        [
            "audit_id",
            "display_timestamp",
            "decision",
            "risk_level",
            "review_status",
            "barcode_type",
            "gtin",
            "sku_name",
            "parsed_expiry",
            "manual_entry_status",
            "evidence_status",
            "reason_short",
            "scan_id",
        ]
    ].rename(
        columns={
            "audit_id": "Audit ID",
            "display_timestamp": "Time",
            "decision": "Decision",
            "risk_level": "Risk",
            "review_status": "Review",
            "barcode_type": "Barcode",
            "gtin": "GTIN",
            "sku_name": "SKU",
            "parsed_expiry": "Expiry",
            "manual_entry_status": "Manual Entry",
            "evidence_status": "Evidence",
            "reason_short": "Reason",
            "scan_id": "Scan ID",
        }
    )

    event = st.dataframe(
        table,
        hide_index=True,
        use_container_width=True,
        height=400,
        on_select="rerun",
        selection_mode="single-row",
        column_config={
            "Audit ID": st.column_config.TextColumn("Audit ID", width="small"),
            "Time": st.column_config.TextColumn("Time", width="small"),
            "Decision": st.column_config.TextColumn("Decision", width="small"),
            "Risk": st.column_config.TextColumn("Risk", width="small"),
            "Review": st.column_config.TextColumn("Review", width="small"),
            "Barcode": st.column_config.TextColumn("Barcode", width="small"),
            "GTIN": st.column_config.TextColumn("GTIN", width="medium"),
            "SKU": st.column_config.TextColumn("SKU", width="medium"),
            "Expiry": st.column_config.TextColumn("Expiry", width="small"),
            "Manual Entry": st.column_config.TextColumn("Manual Entry", width="medium"),
            "Evidence": st.column_config.TextColumn("Evidence", width="small"),
            "Reason": st.column_config.TextColumn("Reason", width="large"),
            "Scan ID": st.column_config.TextColumn("Scan ID", width="medium"),
        },
    )

    selected_rows = _selected_rows(event)
    if selected_rows:
        selected_scan_id = table.iloc[selected_rows[0]]["Scan ID"]
        st.session_state["selected_audit_scan_id"] = selected_scan_id
    else:
        valid_ids = set(table["Scan ID"])
        selected_scan_id = st.session_state.get("selected_audit_scan_id")
        if selected_scan_id not in valid_ids:
            selected_scan_id = table.iloc[0]["Scan ID"]
            st.session_state["selected_audit_scan_id"] = selected_scan_id

    selected_row = table[table["Scan ID"] == selected_scan_id].iloc[0]
    st.caption(
        f"Selected {selected_row['Audit ID']} | {selected_row['Decision']} | "
        f"{selected_row['Review']} | {selected_row['SKU']}"
    )
    return str(selected_scan_id)


def render_record(record: dict[str, Any]) -> None:
    render_record_header(record)
    render_summary_grid(record)

    render_evidence(record)
    render_event_timeline(record)

    render_inventory_entry(record)
    render_technical_evidence(record)


def render_record_header(record: dict[str, Any]) -> None:
    audit_id = _audit_id(record["scan_id"])
    st.markdown(
        f"""
        <div class="audit-header">
          <div>
            <div class="audit-id">{_escape(audit_id)}</div>
            <div class="scan-id">{_escape(record["scan_id"])}</div>
            <div class="audit-reason">{_escape(record.get("reason") or "No reason recorded")}</div>
          </div>
          <div class="audit-badges">
            <span class="badge">{_escape(record.get("decision") or "UNKNOWN")}</span>
            <span class="badge badge-risk">{_escape(record.get("risk_level") or "UNKNOWN")}</span>
            <span class="badge">{_escape(record.get("review_status") or "Unknown")}</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_summary_grid(record: dict[str, Any]) -> None:
    values = [
        ("GTIN", record.get("gtin") or "Not confirmed"),
        ("SKU", record.get("sku_name") or "Unknown SKU"),
        ("Category", record.get("category") or "N/A"),
        ("Barcode", record.get("barcode_type") or "NONE"),
        ("Expiry", record.get("parsed_expiry") or "Not confirmed"),
        ("Batch", record.get("parsed_batch") or "Not confirmed"),
        ("OCR", f"{float(record.get('ocr_confidence') or 0):.2f}"),
        ("Source", record.get("extraction_source") or "UNKNOWN"),
    ]
    st.markdown(
        '<div class="audit-summary-grid">'
        + "".join(
            f'<div class="audit-cell"><div class="audit-label">{_escape(label)}</div>'
            f'<div class="audit-value">{_escape(value)}</div></div>'
            for label, value in values
        )
        + "</div>",
        unsafe_allow_html=True,
    )


def render_evidence(record: dict[str, Any]) -> None:
    st.subheader("Image Evidence")
    image_path = Path(record.get("image_path") or "")
    processed_path = Path(record.get("processed_image_path") or "")
    image_col, processed_col = st.columns(2)
    with image_col:
        if image_path.exists():
            st.image(str(image_path), caption="Original upload", use_container_width=True)
        else:
            st.info("Original image missing.")
    with processed_col:
        if processed_path.exists():
            st.image(str(processed_path), caption="Processed evidence", use_container_width=True)
        else:
            st.info("Processed image missing.")


def render_event_timeline(record: dict[str, Any]) -> None:
    st.subheader("Audit Timeline")
    events = fetch_audit_events(record["scan_id"])
    if not events:
        st.info("No audit events recorded.")
        return

    event_df = pd.DataFrame(events)
    event_df["timestamp_utc"] = pd.to_datetime(event_df["timestamp"], errors="coerce", utc=True)
    event_df["Time"] = event_df["timestamp_utc"].dt.tz_convert("Asia/Kolkata").dt.strftime(
        "%d %b, %H:%M"
    )
    event_df = event_df.rename(columns={"event_type": "Event", "event_text": "Details"})

    st.markdown(
        '<div class="timeline-list">'
        + "".join(
            '<div class="timeline-item">'
            f'<div class="timeline-time">{_escape(row.Time)}</div>'
            f'<div class="timeline-event">{_escape(row.Event)}</div>'
            f'<div class="timeline-detail">{_escape(row.Details)}</div>'
            "</div>"
            for row in event_df.itertuples()
        )
        + "</div>",
        unsafe_allow_html=True,
    )

    if record.get("manual_corrected_by"):
        st.info(
            "Supervisor correction: "
            f"{record.get('manual_corrected_by')} | "
            f"{record.get('manual_correction_reason') or 'No correction note'}"
        )


def render_inventory_entry(record: dict[str, Any]) -> None:
    st.subheader("Locked Inventory Entry")
    cols = st.columns(5)
    cols[0].text_input("GTIN", value=record.get("gtin") or "Not confirmed", disabled=True)
    cols[1].text_input("SKU", value=record.get("sku_name") or "Unknown SKU", disabled=True)
    cols[2].text_input("Batch", value=record.get("parsed_batch") or "Not confirmed", disabled=True)
    cols[3].text_input(
        "Expiry",
        value=(record.get("parsed_expiry") or "Not confirmed") + " (locked)",
        disabled=True,
    )
    cols[4].text_input(
        "Manual Entry",
        value=record.get("manual_entry_status") or "LOCKED",
        disabled=True,
    )


def render_technical_evidence(record: dict[str, Any]) -> None:
    with st.expander("OCR Text"):
        st.text_area("Raw OCR text", value=record.get("raw_ocr_text") or "", height=120)

    with st.expander("Barcode Payload"):
        st.code(record.get("barcode_payload") or "No barcode payload recorded.")

    with st.expander("Stored Extraction JSON"):
        try:
            st.json(json.loads(record.get("extraction_json") or "{}"))
        except json.JSONDecodeError:
            st.code(record.get("extraction_json") or "")


def inject_audit_styles() -> None:
    st.markdown(
        """
        <style>
        .audit-header {
            display: flex;
            justify-content: space-between;
            gap: 1rem;
            align-items: flex-start;
            padding: 0.9rem 1rem;
            border: 1px solid rgba(255,255,255,0.12);
            border-radius: 8px;
            background: rgba(255,255,255,0.035);
            margin-bottom: 0.75rem;
        }
        .audit-id {
            font-size: 1.25rem;
            font-weight: 750;
            line-height: 1.2;
        }
        .scan-id {
            margin-top: 0.2rem;
            color: rgba(255,255,255,0.58);
            font-size: 0.86rem;
        }
        .audit-reason {
            margin-top: 0.45rem;
            color: rgba(255,255,255,0.74);
            line-height: 1.35;
        }
        .audit-badges {
            display: flex;
            gap: 0.4rem;
            flex-wrap: wrap;
            justify-content: flex-end;
        }
        .badge {
            display: inline-flex;
            align-items: center;
            padding: 0.22rem 0.55rem;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 700;
            background: rgba(255,255,255,0.10);
            color: rgba(255,255,255,0.88);
            white-space: nowrap;
        }
        .badge-risk {
            background: rgba(176, 96, 0, 0.22);
            color: #ffcd8a;
        }
        .audit-summary-grid {
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 0.6rem;
            margin-bottom: 1rem;
        }
        .audit-cell {
            border: 1px solid rgba(255,255,255,0.10);
            border-radius: 8px;
            padding: 0.65rem 0.75rem;
            background: rgba(255,255,255,0.025);
            min-width: 0;
        }
        .audit-label {
            color: rgba(255,255,255,0.56);
            font-size: 0.76rem;
            margin-bottom: 0.25rem;
        }
        .audit-value {
            color: rgba(255,255,255,0.92);
            font-size: 0.95rem;
            font-weight: 650;
            overflow-wrap: anywhere;
        }
        .timeline-list {
            display: flex;
            flex-direction: column;
            gap: 0.45rem;
            margin: 0.25rem 0 1rem 0;
        }
        .timeline-item {
            display: grid;
            grid-template-columns: 7.5rem 13rem minmax(0, 1fr);
            gap: 0.75rem;
            align-items: start;
            padding: 0.65rem 0.75rem;
            border: 1px solid rgba(255,255,255,0.10);
            border-radius: 8px;
            background: rgba(255,255,255,0.025);
        }
        .timeline-time {
            color: rgba(255,255,255,0.62);
            font-size: 0.86rem;
            white-space: nowrap;
        }
        .timeline-event {
            color: rgba(255,255,255,0.92);
            font-size: 0.9rem;
            font-weight: 700;
            overflow-wrap: anywhere;
        }
        .timeline-detail {
            color: rgba(255,255,255,0.78);
            font-size: 0.9rem;
            line-height: 1.35;
            overflow-wrap: anywhere;
        }
        @media (max-width: 900px) {
            .audit-header {
                flex-direction: column;
            }
            .audit-summary-grid {
                grid-template-columns: repeat(2, minmax(0, 1fr));
            }
            .timeline-item {
                grid-template-columns: 1fr;
                gap: 0.25rem;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _evidence_status(row: pd.Series) -> str:
    image_present = bool(row.get("image_path"))
    processed_present = bool(row.get("processed_image_path"))
    if image_present and processed_present:
        return "Complete"
    if image_present or processed_present:
        return "Partial"
    return "Missing"


def _audit_id(scan_id: str) -> str:
    compact = str(scan_id).replace("scan_", "").replace("-", "")
    return f"AUD-{compact[:10].upper()}"


def _selected_rows(event: object) -> list[int]:
    if isinstance(event, dict):
        rows = event.get("selection", {}).get("rows", [])
        return list(rows or [])

    selection = getattr(event, "selection", None)
    if selection is None:
        return []
    if isinstance(selection, dict):
        return list(selection.get("rows", []) or [])
    return list(getattr(selection, "rows", []) or [])


def _short(value: str, max_chars: int) -> str:
    if len(value) <= max_chars:
        return value
    return value[: max_chars - 1] + "..."


def _escape(value: object) -> str:
    return html.escape(str(value))


if __name__ == "__main__":
    main()
