from __future__ import annotations

from pathlib import Path
from typing import Any

import streamlit as st

from modules.branding import (
    LOGO_PATH,
    inject_brand_styles,
    page_title,
    render_sidebar_brand,
)
from modules.pipeline import process_scan
from modules.sku_lookup import DEFAULT_SKU_MASTER, load_sku_master


ROOT_DIR = Path(__file__).resolve().parents[1]
PROCESSING_MODE = "Real OCR/Barcode Mode"


DECISION_COLORS = {
    "ACCEPT": "#188038",
    "REJECT": "#b3261e",
    "QUARANTINE": "#b06000",
    "BLOCK": "#8c1d18",
    "SUPERVISOR REVIEW": "#5f6368",
}


def main() -> None:
    st.set_page_config(page_title=page_title("Scan Product"), page_icon=str(LOGO_PATH), layout="wide")
    inject_brand_styles()
    render_sidebar_brand()
    st.title("Scan Product")
    st.caption("Upload product or carton evidence for OCR, barcode, and expiry validation.")

    load_sku_master(DEFAULT_SKU_MASTER)

    with st.sidebar:
        st.header("Operator")
        operator_id = st.text_input("Operator ID", value="operator-001")
        location = st.text_input("Location", value="dark-store-001")

        st.header("Processing")
        st.caption("Real OCR/barcode processing is always enabled.")

    col_upload, col_inputs = st.columns([1, 1])
    with col_upload:
        uploaded_file = st.file_uploader(
            "Upload product/package image",
            type=["jpg", "jpeg", "png"],
        )
        if uploaded_file:
            st.image(uploaded_file, caption="Uploaded image", use_container_width=True)

    with col_inputs:
        st.info("The scan uses installed OCR and barcode engines only.")

    process_clicked = st.button(
        "Process scan",
        type="primary",
        disabled=uploaded_file is None,
        use_container_width=True,
    )

    if process_clicked and uploaded_file:
        with st.spinner("Processing image and validating expiry evidence..."):
            result = process_scan(
                uploaded_file,
                operator_id=operator_id,
                location=location,
                processing_mode=PROCESSING_MODE,
            )
        render_result(result)


def render_result(result: dict[str, Any]) -> None:
    validation = result["validation"]
    decision = validation["decision"]
    color = DECISION_COLORS.get(decision, "#5f6368")

    st.divider()
    st.markdown(
        f"""
        <div style="display:inline-block;padding:0.45rem 0.75rem;border-radius:8px;
        background:{color};color:white;font-weight:700;letter-spacing:0;">
        {decision}
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.write(validation["reason"])

    extracted = result["extracted"]

    metric_cols = st.columns(6)
    metric_cols[0].metric("Risk", validation["risk_level"])
    metric_cols[1].metric(
        "Remaining shelf life",
        "N/A"
        if validation["remaining_shelf_life_days"] is None
        else f"{validation['remaining_shelf_life_days']} days",
    )
    metric_cols[2].metric("OCR confidence", f"{result['ocr']['confidence']:.2f}")
    metric_cols[3].metric("OCR engine", result["ocr"]["engine"])
    metric_cols[4].metric("OCR device", result["ocr"].get("device") or "N/A")
    metric_cols[5].metric("Source", extracted["extraction_source"])

    evidence_cols = st.columns(2)
    with evidence_cols[0]:
        st.subheader("Original image")
        st.image(result["image_path"], caption="Original upload", use_container_width=True)
    with evidence_cols[1]:
        st.subheader("Processed image")
        st.image(result["processed_image_path"], caption="OCR-ready image", use_container_width=True)

    st.subheader("Evidence Fusion")
    barcode_type = extracted.get("barcode_type") or result["barcode"].get("barcode_type")
    barcode_expiry = extracted.get("barcode_expiry") or "N/A"
    if barcode_type == "ITF_14":
        barcode_expiry = "Not encoded"

    fusion_cols = st.columns(6)
    fusion_cols[0].metric("Barcode Type", barcode_type or "N/A")
    fusion_cols[1].metric("OCR Expiry", extracted.get("ocr_expiry") or "N/A")
    fusion_cols[2].metric("Barcode Expiry", barcode_expiry)
    fusion_cols[3].metric("Final Expiry Used", extracted.get("final_expiry") or "N/A")
    fusion_cols[4].metric("Mismatch", extracted.get("mismatch_status") or "N/A")
    fusion_cols[5].metric("Source", extracted.get("extraction_source") or "N/A")
    if result["barcode"].get("barcode_note"):
        st.info(result["barcode"]["barcode_note"])

    render_detected_date_candidates(result)
    render_inventory_preview(result)

    col_left, col_right = st.columns([1, 1])
    with col_left:
        st.subheader("Raw OCR")
        st.text_area("Raw OCR text", value=result["ocr"]["raw_text"], height=130)
    with col_right:
        st.subheader("Extracted fields")
        st.json(
            {
                "extracted": result["extracted"],
                "sku": result["sku"],
                "barcode": {
                    key: result["barcode"].get(key)
                    for key in [
                        "barcode_found",
                        "barcode_type",
                        "gtin",
                        "expiry_date",
                        "best_before_date",
                        "batch",
                        "payload",
                        "decoder",
                        "symbology",
                        "pack_level",
                        "barcode_note",
                        "parse_error",
                    ]
                },
            }
        )

    with st.expander("Full extraction payload"):
        st.json(result)


def render_detected_date_candidates(result: dict[str, Any]) -> None:
    extracted = result["extracted"]
    validation = result["validation"]
    date_candidates = extracted.get("date_candidates") or []
    time_candidates = extracted.get("time_candidates") or []

    if not date_candidates and not time_candidates:
        return

    st.subheader("Detected Date Candidates")
    primary_candidate = _primary_date_candidate(date_candidates, extracted)
    if primary_candidate:
        st.caption("Primary Expiry Evidence")
        primary_cols = st.columns(4)
        primary_cols[0].text_input(
            "Raw Date Text",
            value=primary_candidate.get("raw") or "Not found",
            disabled=True,
        )
        primary_cols[1].text_input(
            "Parsed Date",
            value=primary_candidate.get("date") or "Not found",
            disabled=True,
        )
        primary_cols[2].text_input(
            "Date Label",
            value=primary_candidate.get("label") or "Unknown",
            disabled=True,
        )
        primary_cols[3].text_input(
            "Expiry Evidence",
            value="Confirmed" if extracted.get("final_expiry") else "Not confirmed",
            disabled=True,
        )

    if date_candidates:
        st.caption("All Date Candidates")
        st.dataframe(
            [
                {
                    "Raw Date Text": candidate.get("raw") or "",
                    "Parsed Date": candidate.get("date") or "",
                    "Label": candidate.get("label") or "Unknown",
                }
                for candidate in date_candidates
            ],
            use_container_width=True,
            hide_index=True,
        )

    time_col = st.columns(1)[0]
    time_col.text_input(
        "Time Candidate",
        value=", ".join(time_candidates) if time_candidates else "Not found",
        disabled=True,
    )

    if extracted.get("extraction_source") == "UNLABELLED_DATE_DETECTED":
        st.info("A date was detected, but no expiry-related keyword was found nearby.")
    if validation.get("risk_warning"):
        st.warning(validation["risk_warning"])


def _primary_date_candidate(
    date_candidates: list[dict[str, Any]], extracted: dict[str, Any]
) -> dict[str, Any] | None:
    final_expiry = extracted.get("final_expiry")
    for candidate in date_candidates:
        if candidate.get("label") == "Expiry" and candidate.get("date") == final_expiry:
            return candidate
    for candidate in date_candidates:
        if candidate.get("label") == "Expiry":
            return candidate
    for candidate in date_candidates:
        if candidate.get("date") == final_expiry:
            return candidate
    return date_candidates[0] if date_candidates else None


def render_inventory_preview(result: dict[str, Any]) -> None:
    extracted = result["extracted"]
    sku = result.get("sku") or {}
    validation = result["validation"]

    st.subheader("Inventory Entry Preview")
    st.caption("Manual expiry entry is disabled in the inwarding flow.")
    fields = st.columns(5)
    fields[0].text_input("GTIN", value=extracted.get("gtin") or "Not confirmed", disabled=True)
    fields[1].text_input("SKU Name", value=sku.get("sku_name") or "Unknown SKU", disabled=True)
    fields[2].text_input("Batch", value=extracted.get("batch") or "Not confirmed", disabled=True)
    fields[3].text_input(
        "Expiry Date",
        value=(extracted.get("final_expiry") or "Not confirmed") + " (locked)",
        disabled=True,
    )
    fields[4].text_input("Decision", value=validation["decision"], disabled=True)

    if sku.get("pack_level") or sku.get("units_per_case") or sku.get("parent_gtin"):
        pack_fields = st.columns(3)
        pack_fields[0].text_input(
            "Pack Level",
            value=sku.get("pack_level") or "N/A",
            disabled=True,
        )
        pack_fields[1].text_input(
            "Units Per Case",
            value=str(sku.get("units_per_case") or "N/A"),
            disabled=True,
        )
        pack_fields[2].text_input(
            "Parent GTIN",
            value=sku.get("parent_gtin") or "N/A",
            disabled=True,
        )

    if validation["decision"] in {"BLOCK", "QUARANTINE", "SUPERVISOR REVIEW"}:
        st.warning("Supervisor review or exception handling is required before inventory acceptance.")
    else:
        st.success("Expiry entry is machine-filled and locked for inwarding.")

if __name__ == "__main__":
    main()
