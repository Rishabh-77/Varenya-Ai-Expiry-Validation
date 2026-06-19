from __future__ import annotations

import importlib
import json
from pathlib import Path
from types import ModuleType

import pandas as pd
import streamlit as st

from modules.branding import (
    LOGO_PATH,
    inject_brand_styles,
    page_title,
    render_sidebar_brand,
)


def _load_audit_logger() -> ModuleType:
    module = importlib.import_module("modules.audit_logger")
    required_names = (
        "apply_supervisor_correction",
        "fetch_audit_events",
        "fetch_scan",
        "fetch_scans",
        "init_db",
        "update_supervisor_review",
    )
    if not all(hasattr(module, name) for name in required_names):
        importlib.invalidate_caches()
        module = importlib.reload(module)
    return module


audit_logger = _load_audit_logger()
REVIEWABLE_STATUSES = {"Pending"}


def main() -> None:
    st.set_page_config(page_title=page_title("Supervisor Review"), page_icon=str(LOGO_PATH), layout="wide")
    audit_logger.init_db()
    inject_brand_styles()
    inject_review_styles()
    render_sidebar_brand()

    st.title("Supervisor Review")
    st.caption("Resolve exception cases before stock is accepted into inventory.")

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

    selected_scan_id = render_pending_queue(pending)
    st.divider()
    record = audit_logger.fetch_scan(selected_scan_id)
    if record:
        render_review_detail(record)


def prepare_review_frame(scans: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(scans)
    df["timestamp_utc"] = pd.to_datetime(df["timestamp"], errors="coerce", utc=True)
    df["timestamp_local"] = df["timestamp_utc"].dt.tz_convert("Asia/Kolkata")
    df["display_timestamp"] = df["timestamp_local"].dt.strftime("%d %b, %H:%M")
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
    high_risk_pending = int(
        ((df["review_status"] == "Pending") & (df["risk_level"] == "HIGH")).sum()
    )
    approved = int((df["review_status"] == "Approved").sum())
    rejected = int((df["review_status"] == "Rejected").sum())

    cols = st.columns(4)
    cols[0].metric("Pending", pending)
    cols[1].metric("High risk", high_risk_pending)
    cols[2].metric("Approved", approved)
    cols[3].metric("Rejected", rejected)


def render_pending_queue(pending: pd.DataFrame) -> str:
    st.subheader("Review Queue")
    queue = pending.reset_index(drop=True).copy()
    queue["Review ID"] = queue["scan_id"].map(_review_id)
    queue["Scan ID"] = queue["scan_id"]
    queue["Time"] = queue["display_timestamp"]
    queue["Risk"] = queue["risk_level"]
    queue["Barcode"] = queue["barcode_type"]
    queue["GTIN"] = queue["gtin"]
    queue["SKU"] = queue["sku_name"]
    queue["Expiry"] = queue["parsed_expiry"]
    queue["Reason"] = queue["reason"].map(lambda value: _short(str(value), 96))

    table = queue[
        [
            "Review ID",
            "Time",
            "Risk",
            "Barcode",
            "GTIN",
            "SKU",
            "Expiry",
            "Reason",
            "Scan ID",
        ]
    ]
    event = st.dataframe(
        table,
        hide_index=True,
        use_container_width=True,
        height=360,
        on_select="rerun",
        selection_mode="single-row",
        column_config={
            "Review ID": st.column_config.TextColumn("Review ID", width="small"),
            "Time": st.column_config.TextColumn("Time", width="small"),
            "Risk": st.column_config.TextColumn("Risk", width="small"),
            "Barcode": st.column_config.TextColumn("Barcode", width="small"),
            "GTIN": st.column_config.TextColumn("GTIN", width="medium"),
            "SKU": st.column_config.TextColumn("SKU", width="medium"),
            "Expiry": st.column_config.TextColumn("Expiry", width="small"),
            "Reason": st.column_config.TextColumn("Reason", width="large"),
            "Scan ID": st.column_config.TextColumn("Scan ID", width="medium"),
        },
    )

    selected_rows = _selected_rows(event)
    if selected_rows:
        selected_scan_id = table.iloc[selected_rows[0]]["Scan ID"]
        st.session_state["selected_review_scan_id"] = selected_scan_id
    else:
        valid_ids = set(table["Scan ID"])
        selected_scan_id = st.session_state.get("selected_review_scan_id")
        if selected_scan_id not in valid_ids:
            selected_scan_id = table.iloc[0]["Scan ID"]
            st.session_state["selected_review_scan_id"] = selected_scan_id

    selected_row = table[table["Scan ID"] == selected_scan_id].iloc[0]
    st.caption(
        f"Selected {selected_row['Review ID']} | {selected_row['Risk']} | "
        f"{selected_row['Barcode']} | {selected_row['SKU']}"
    )
    return selected_scan_id


def render_review_detail(record: dict) -> None:
    render_case_header(record)
    render_correction_form(record)
    render_action_form(record)
    render_evidence(record)
    render_debug_panels(record)


def render_case_header(record: dict) -> None:
    status = record.get("review_status") or "Pending"
    risk = record.get("risk_level") or "UNKNOWN"
    st.markdown(
        f"""
        <div class="case-header">
          <div>
            <div class="case-id">{record["scan_id"]}</div>
            <div class="case-reason">{record.get("reason") or ""}</div>
          </div>
          <div class="case-badges">
            <span class="badge badge-risk">{risk}</span>
            <span class="badge">{status}</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    values = [
        ("GTIN", record.get("gtin") or "Not confirmed"),
        ("SKU", record.get("sku_name") or "Unknown SKU"),
        ("Barcode", record.get("barcode_type") or "N/A"),
        ("Expiry", record.get("parsed_expiry") or "Not confirmed"),
        ("Batch", record.get("parsed_batch") or "Not confirmed"),
        ("Source", record.get("extraction_source") or "N/A"),
    ]
    st.markdown(
        '<div class="summary-grid">'
        + "".join(
            f'<div class="summary-cell"><div class="summary-label">{label}</div>'
            f'<div class="summary-value">{value}</div></div>'
            for label, value in values
        )
        + "</div>",
        unsafe_allow_html=True,
    )


def render_action_form(record: dict) -> None:
    st.subheader("Decision")
    if record.get("review_status") != "Pending":
        st.info(
            f"Review closed as {record.get('review_status')}. "
            f"Action: {record.get('supervisor_action') or 'N/A'}"
        )
        return

    if not record.get("parsed_expiry"):
        st.warning("Add a confirmed expiry date before approving inwarding. Rejection remains available.")

    st.markdown('<div class="review-action-form">', unsafe_allow_html=True)
    with st.form(f"review_{record['scan_id']}"):
        supervisor_id = st.text_input("Supervisor ID", value="supervisor-001")
        reason = st.text_area(
            "Reason",
            placeholder="Example: physical carton label checked; expiry evidence missing; supplier issue confirmed.",
            height=90,
        )
        approve_col, reject_col = st.columns(2)
        approve_clicked = approve_col.form_submit_button("Approve inwarding", type="primary")
        reject_clicked = reject_col.form_submit_button("Reject inwarding")
    st.markdown("</div>", unsafe_allow_html=True)

    if not (approve_clicked or reject_clicked):
        return
    if not supervisor_id.strip():
        st.error("Supervisor ID is required.")
        return
    if not reason.strip():
        st.error("Reason is required.")
        return
    if approve_clicked and not record.get("parsed_expiry"):
        st.error("Expiry must be confirmed in the correction form before approval.")
        return

    action = "APPROVE_INWARD" if approve_clicked else "REJECT_INWARD"
    try:
        audit_logger.update_supervisor_review(record["scan_id"], action, supervisor_id, reason)
    except ValueError as exc:
        st.error(str(exc))
        return
    st.success("Supervisor decision saved.")
    st.rerun()


def render_correction_form(record: dict) -> None:
    if record.get("review_status") != "Pending":
        return

    missing = _missing_fields(record)
    title = "Correct Missing Data"
    if missing:
        title += f" ({', '.join(missing)})"

    with st.expander(title, expanded=bool(missing)):
        st.caption(
            "Use this only after checking the physical pack/carton evidence. "
            "Saved corrections stay locked and are written to the audit timeline."
        )
        st.markdown('<div class="correction-form">', unsafe_allow_html=True)
        with st.form(f"correction_{record['scan_id']}"):
            supervisor_id = st.text_input(
                "Supervisor ID",
                value=record.get("manual_corrected_by") or "supervisor-001",
                key=f"correction_supervisor_{record['scan_id']}",
            )
            row_1 = st.columns(3)
            expiry_date = row_1[0].text_input(
                "Expiry Date",
                value=record.get("parsed_expiry") or "",
                placeholder="YYYY-MM-DD",
                key=f"correction_expiry_{record['scan_id']}",
            )
            mfg_date = row_1[1].text_input(
                "MFG / PKD Date",
                value=record.get("parsed_mfg_date") or "",
                placeholder="YYYY-MM-DD",
                key=f"correction_mfg_{record['scan_id']}",
            )
            batch = row_1[2].text_input(
                "Batch / Lot",
                value=record.get("parsed_batch") or "",
                key=f"correction_batch_{record['scan_id']}",
            )

            row_2 = st.columns(3)
            gtin = row_2[0].text_input(
                "GTIN / Carton GTIN",
                value=record.get("gtin") or "",
                key=f"correction_gtin_{record['scan_id']}",
            )
            sku_name = row_2[1].text_input(
                "SKU Name",
                value=record.get("sku_name") or "",
                key=f"correction_sku_{record['scan_id']}",
            )
            category = row_2[2].text_input(
                "Category",
                value=record.get("category") or "",
                key=f"correction_category_{record['scan_id']}",
            )

            min_shelf_life_days = st.text_input(
                "Minimum Shelf Life Days",
                value=_text_or_blank(record.get("min_shelf_life_days")),
                key=f"correction_threshold_{record['scan_id']}",
            )
            reason = st.text_area(
                "Correction Note",
                value=record.get("manual_correction_reason") or "",
                placeholder="Example: expiry verified on carton side panel; OCR missed dot-matrix print.",
                height=80,
                key=f"correction_reason_{record['scan_id']}",
            )
            save_clicked = st.form_submit_button("Save corrected data", type="primary")
        st.markdown("</div>", unsafe_allow_html=True)

        if not save_clicked:
            return
        corrections = {
            "expiry_date": expiry_date,
            "mfg_date": mfg_date,
            "gtin": gtin,
            "batch": batch,
            "sku_name": sku_name,
            "category": category,
            "min_shelf_life_days": min_shelf_life_days,
        }
        try:
            audit_logger.apply_supervisor_correction(
                record["scan_id"],
                supervisor_id,
                corrections,
                reason,
            )
        except ValueError as exc:
            st.error(str(exc))
            return
        st.success("Corrected data saved to the audit trail.")
        st.rerun()


def render_evidence(record: dict) -> None:
    st.subheader("Evidence")
    image_path = Path(record.get("image_path") or "")
    processed_path = Path(record.get("processed_image_path") or "")
    image_col, processed_col = st.columns(2)
    with image_col:
        if image_path.exists():
            st.image(str(image_path), caption="Original", width=380)
        else:
            st.info("Original image not found.")
    with processed_col:
        if processed_path.exists():
            st.image(str(processed_path), caption="Processed", width=380)
        else:
            st.info("Processed image not found.")


def render_debug_panels(record: dict) -> None:
    with st.expander("OCR text"):
        st.text_area("Raw OCR text", value=record.get("raw_ocr_text") or "", height=120)

    with st.expander("Extraction evidence"):
        try:
            st.json(json.loads(record.get("extraction_json") or "{}"))
        except json.JSONDecodeError:
            st.code(record.get("extraction_json") or "")

    with st.expander("Review timeline"):
        events = audit_logger.fetch_audit_events(record["scan_id"])
        if not events:
            st.info("No audit events recorded.")
            return
        event_df = pd.DataFrame(events)
        event_df["timestamp_utc"] = pd.to_datetime(event_df["timestamp"], errors="coerce", utc=True)
        event_df["display_timestamp"] = event_df["timestamp_utc"].dt.tz_convert(
            "Asia/Kolkata"
        ).dt.strftime("%d %b, %H:%M")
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


def inject_review_styles() -> None:
    st.markdown(
        """
        <style>
        .case-header {
            display: flex;
            justify-content: space-between;
            gap: 1rem;
            align-items: flex-start;
            padding: 0.85rem 1rem;
            border: 1px solid rgba(255,255,255,0.12);
            border-radius: 8px;
            background: rgba(255,255,255,0.035);
            margin-bottom: 0.75rem;
        }
        .case-id {
            font-size: 1.35rem;
            font-weight: 700;
            line-height: 1.25;
        }
        .case-reason {
            margin-top: 0.35rem;
            color: rgba(255,255,255,0.72);
            line-height: 1.35;
        }
        .case-badges {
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
        .summary-grid {
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 0.6rem;
            margin-bottom: 1rem;
        }
        .summary-cell {
            border: 1px solid rgba(255,255,255,0.10);
            border-radius: 8px;
            padding: 0.65rem 0.75rem;
            background: rgba(255,255,255,0.025);
            min-width: 0;
        }
        .summary-label {
            color: rgba(255,255,255,0.56);
            font-size: 0.76rem;
            margin-bottom: 0.25rem;
        }
        .summary-value {
            color: rgba(255,255,255,0.92);
            font-size: 0.95rem;
            font-weight: 650;
            overflow-wrap: anywhere;
        }
        div[data-testid="stFormSubmitButton"] button[data-testid*="primary"],
        div[data-testid="stFormSubmitButton"] button[kind="primary"] {
            background: #0b8f00 !important;
            border-color: #0b8f00 !important;
            color: #ffffff !important;
        }
        div[data-testid="stFormSubmitButton"] button[data-testid*="primary"]:hover,
        div[data-testid="stFormSubmitButton"] button[kind="primary"]:hover {
            background: #10a700 !important;
            border-color: #10a700 !important;
            color: #ffffff !important;
        }
        div[data-testid="stFormSubmitButton"] button[data-testid*="secondary"],
        div[data-testid="stFormSubmitButton"] button[kind="secondary"] {
            background: #b3261e !important;
            border-color: #b3261e !important;
            color: #ffffff !important;
        }
        div[data-testid="stFormSubmitButton"] button[data-testid*="secondary"]:hover,
        div[data-testid="stFormSubmitButton"] button[kind="secondary"]:hover {
            background: #d93025 !important;
            border-color: #d93025 !important;
            color: #ffffff !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _short(value: str, max_chars: int) -> str:
    if len(value) <= max_chars:
        return value
    return value[: max_chars - 1] + "..."


def _review_id(scan_id: str) -> str:
    compact = scan_id.replace("scan_", "").replace("-", "")
    return f"REV-{compact[:10].upper()}"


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


def _missing_fields(record: dict) -> list[str]:
    missing = []
    if not record.get("parsed_expiry"):
        missing.append("expiry")
    if not record.get("gtin"):
        missing.append("GTIN")
    if not record.get("parsed_batch"):
        missing.append("batch")
    return missing


def _text_or_blank(value: object) -> str:
    if value is None:
        return ""
    return str(value)


if __name__ == "__main__":
    main()
