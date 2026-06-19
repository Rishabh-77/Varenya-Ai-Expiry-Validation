from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

from modules.audit_logger import fetch_scans, init_db, summary_metrics
from modules.branding import (
    LOGO_PATH,
    inject_brand_styles,
    page_title,
    render_sidebar_brand,
)


ROOT_DIR = Path(__file__).resolve().parent


def main() -> None:
    st.set_page_config(
        page_title=page_title(),
        page_icon=str(LOGO_PATH),
        layout="wide",
        initial_sidebar_state="expanded",
    )
    init_db()
    inject_brand_styles()
    render_sidebar_brand()

    st.title("Operations Overview")
    st.caption("Machine-verified inwarding control layer for expiry and batch validation.")

    metrics = summary_metrics()
    decision_counts = metrics["decision_counts"]
    cols = st.columns(6)
    cols[0].metric("Total scans", metrics["total_scans"])
    cols[1].metric("Accepted", decision_counts["ACCEPT"])
    cols[2].metric("Rejected", decision_counts["REJECT"])
    cols[3].metric("Quarantined", decision_counts["QUARANTINE"])
    cols[4].metric("Blocked", decision_counts["BLOCK"])
    cols[5].metric("Review", decision_counts["SUPERVISOR REVIEW"])

    col_a, col_b, col_c = st.columns(3)
    col_a.metric("Manual entries prevented", metrics["manual_entries_prevented"])
    col_b.metric("Potential errors blocked", metrics["potential_errors_blocked"])
    col_c.metric("Average OCR confidence", f"{metrics['average_ocr_confidence']:.2f}")

    scans = fetch_scans(limit=50)
    if scans:
        st.subheader("Recent inwarding decisions")
        display_cols = [
            "timestamp",
            "decision",
            "risk_level",
            "gtin",
            "sku_name",
            "parsed_expiry",
            "remaining_shelf_life_days",
            "reason",
        ]
        st.dataframe(
            pd.DataFrame(scans)[display_cols],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No scans yet. Open the Scan Product page to process a product image.")


if __name__ == "__main__":
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx

        running_in_streamlit = get_script_run_ctx(suppress_warning=True) is not None
    except Exception:
        running_in_streamlit = False

    if running_in_streamlit:
        main()
    else:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "streamlit",
                "run",
                str(Path(__file__).resolve()),
                *sys.argv[1:],
            ],
            check=False,
        )
