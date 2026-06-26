from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from modules.audit_logger import fetch_scans, init_db, summary_metrics
from modules.branding import (
    LOGO_PATH,
    inject_brand_styles,
    page_title,
    render_sidebar_brand,
)


DECISION_ORDER = ["ACCEPT", "QUARANTINE", "SUPERVISOR REVIEW", "BLOCK", "REJECT"]
DECISION_COLORS = {
    "ACCEPT": "#188038",
    "REJECT": "#b3261e",
    "QUARANTINE": "#b06000",
    "BLOCK": "#8c1d18",
    "SUPERVISOR REVIEW": "#5f6368",
}
RISK_ORDER = ["LOW", "MEDIUM", "HIGH"]
RISK_COLORS = {
    "LOW": "#188038",
    "MEDIUM": "#b06000",
    "HIGH": "#b3261e",
}


def main() -> None:
    st.set_page_config(page_title=page_title("Dashboard"), page_icon=str(LOGO_PATH), layout="wide")
    init_db()
    inject_brand_styles()
    render_sidebar_brand()
    st.title("Dashboard")
    st.caption("Operational analytics for expiry validation, exceptions, and evidence quality.")

    metrics = summary_metrics()
    scans = fetch_scans(limit=1000)
    if not scans:
        render_empty_dashboard(metrics)
        return

    df = prepare_scan_frame(scans)
    render_kpis(metrics, df)

    overview_tab, operator_tab, exception_tab, evidence_tab, log_tab = st.tabs(
        ["Overview", "Operator Activity", "Exceptions", "Evidence Quality", "Scan Log"]
    )

    with overview_tab:
        render_overview(df)
    with operator_tab:
        render_operator_activity(df)
    with exception_tab:
        render_exceptions(df)
    with evidence_tab:
        render_evidence_quality(df)
    with log_tab:
        render_scan_log(df)


def render_empty_dashboard(metrics: dict) -> None:
    render_kpis(metrics, pd.DataFrame())
    st.info("No scan history yet.")


def render_kpis(metrics: dict, df: pd.DataFrame) -> None:
    counts = metrics["decision_counts"]
    total = metrics["total_scans"]
    accepted = counts["ACCEPT"]
    exception_count = total - accepted
    accept_rate = accepted / total * 100 if total else 0.0
    exception_rate = exception_count / total * 100 if total else 0.0
    avg_remaining = None
    if not df.empty and "remaining_shelf_life_days" in df:
        remaining = df["remaining_shelf_life_days"].dropna()
        avg_remaining = remaining.mean() if not remaining.empty else None

    top = st.columns(6)
    top[0].metric("Total scans", total)
    top[1].metric("Accepted", accepted, f"{accept_rate:.0f}%")
    top[2].metric("Exceptions", exception_count, f"{exception_rate:.0f}%")
    top[3].metric("Pending review", metrics["pending_review_count"])
    top[4].metric("Audit coverage", f"{metrics['audit_coverage_percent']:.0f}%")
    top[5].metric("Avg OCR confidence", f"{metrics['average_ocr_confidence']:.2f}")

    second = st.columns(4)
    second[0].metric("Manual entries prevented", metrics["manual_entries_prevented"])
    second[1].metric("Potential errors blocked", metrics["potential_errors_blocked"])
    second[2].metric(
        "Avg remaining shelf life",
        "N/A" if avg_remaining is None else f"{avg_remaining:.0f} days",
    )
    known_sku_scans = 0
    if not df.empty and "sku_name" in df:
        known_sku_scans = int(df["sku_name"].ne("Unknown SKU").sum())
    second[3].metric("Known SKU scans", known_sku_scans)


def render_overview(df: pd.DataFrame) -> None:
    left, right = st.columns([1.1, 1])
    with left:
        st.subheader("Decision Distribution")
        st.altair_chart(decision_distribution_chart(df), use_container_width=True)
    with right:
        st.subheader("Risk Distribution")
        st.altair_chart(risk_distribution_chart(df), use_container_width=True)

    st.subheader("Scan Volume Over Time")
    st.altair_chart(scan_trend_chart(df), use_container_width=True)

    left, right = st.columns(2)
    with left:
        st.subheader("Shelf-Life by Category")
        chart = shelf_life_chart(df)
        if chart is None:
            st.info("No shelf-life values yet.")
        else:
            st.altair_chart(chart, use_container_width=True)
    with right:
        st.subheader("Top Categories")
        st.altair_chart(category_chart(df), use_container_width=True)


def render_operator_activity(df: pd.DataFrame) -> None:
    st.subheader("Operator Daily Scans")
    if df.empty:
        st.info("No scan history yet.")
        return

    dated = df.dropna(subset=["scan_day"]).copy()
    if dated.empty:
        st.info("No dated scan records available.")
        return

    available_dates = sorted(dated["scan_day"].unique(), reverse=True)
    default_date = available_dates[0]
    selected_date = st.date_input(
        "Scan date",
        value=default_date,
        min_value=min(available_dates),
        max_value=max(available_dates),
    )

    day_df = dated[dated["scan_day"] == selected_date].copy()
    operators = sorted(day_df["operator_id"].dropna().unique())
    operator_options = ["All operators"] + operators
    selected_operator = st.selectbox("Operator", operator_options)
    if selected_operator != "All operators":
        operator_df = day_df[day_df["operator_id"] == selected_operator].copy()
    else:
        operator_df = day_df

    metric_cols = st.columns(5)
    metric_cols[0].metric("Scans on selected day", len(day_df))
    metric_cols[1].metric("Selected operator scans", len(operator_df))
    metric_cols[2].metric("Operators active", len(operators))
    metric_cols[3].metric("Accepted", int(operator_df["decision"].eq("ACCEPT").sum()))
    metric_cols[4].metric("Exceptions", int(operator_df["decision"].ne("ACCEPT").sum()))

    left, right = st.columns([1, 1.2], gap="large")
    with left:
        st.subheader("Scans by Operator")
        st.altair_chart(operator_daily_count_chart(day_df), use_container_width=True)
    with right:
        st.subheader("Decision Mix")
        if operator_df.empty:
            st.info("No scans for this operator/date selection.")
        else:
            st.altair_chart(operator_decision_chart(operator_df), use_container_width=True)

    st.subheader("Scans for Selected Operator and Date")
    if operator_df.empty:
        st.info("No scans for this operator/date selection.")
        return

    display_cols = [
        "display_timestamp",
        "operator_id",
        "scan_id",
        "decision",
        "risk_level",
        "barcode_type",
        "gtin",
        "sku_name",
        "parsed_expiry",
        "review_status",
        "reason",
    ]
    st.dataframe(
        operator_df[display_cols].rename(
            columns={
                "display_timestamp": "Time",
                "operator_id": "Operator",
                "scan_id": "Scan ID",
                "decision": "Decision",
                "risk_level": "Risk",
                "barcode_type": "Barcode",
                "gtin": "GTIN",
                "sku_name": "SKU",
                "parsed_expiry": "Expiry",
                "review_status": "Review",
                "reason": "Reason",
            }
        ),
        hide_index=True,
        use_container_width=True,
        height=360,
    )


def render_exceptions(df: pd.DataFrame) -> None:
    exceptions = df[df["decision"] != "ACCEPT"].copy()
    left, right = st.columns([1.2, 1])
    with left:
        st.subheader("Exception Reasons")
        if exceptions.empty:
            st.success("No exceptions logged.")
        else:
            st.altair_chart(exception_reason_chart(exceptions), use_container_width=True)
    with right:
        st.subheader("Exception Source")
        if exceptions.empty:
            st.success("No exception sources logged.")
        else:
            st.altair_chart(source_chart(exceptions), use_container_width=True)

    st.subheader("Pending Exception Queue")
    pending = df[df["review_status"] == "Pending"].copy()
    if pending.empty:
        st.info("No pending exception items.")
        return

    queue_cols = [
        "display_timestamp",
        "decision",
        "risk_level",
        "barcode_type",
        "gtin",
        "sku_name",
        "parsed_expiry",
        "extraction_source",
        "reason",
    ]
    st.dataframe(
        pending[queue_cols].rename(
            columns={
                "display_timestamp": "Time",
                "decision": "Decision",
                "risk_level": "Risk",
                "barcode_type": "Barcode",
                "gtin": "GTIN",
                "sku_name": "SKU",
                "parsed_expiry": "Expiry",
                "extraction_source": "Source",
                "reason": "Reason",
            }
        ),
        hide_index=True,
        use_container_width=True,
    )


def render_evidence_quality(df: pd.DataFrame) -> None:
    left, right = st.columns(2)
    with left:
        st.subheader("Barcode Coverage")
        st.altair_chart(barcode_type_chart(df), use_container_width=True)
    with right:
        st.subheader("Extraction Source Mix")
        st.altair_chart(source_chart(df), use_container_width=True)

    left, right = st.columns(2)
    with left:
        st.subheader("OCR Confidence")
        st.altair_chart(ocr_confidence_chart(df), use_container_width=True)
    with right:
        st.subheader("Mismatch Status")
        st.altair_chart(mismatch_chart(df), use_container_width=True)

    st.subheader("OCR Reliability by Decision")
    st.altair_chart(ocr_by_decision_chart(df), use_container_width=True)


def render_scan_log(df: pd.DataFrame) -> None:
    st.subheader("Recent Scans")
    display_cols = [
        "display_timestamp",
        "scan_id",
        "decision",
        "risk_level",
        "barcode_type",
        "gtin",
        "sku_name",
        "category",
        "parsed_expiry",
        "remaining_shelf_life_days",
        "ocr_confidence",
        "extraction_source",
        "review_status",
        "reason",
    ]
    table = df[display_cols].rename(
        columns={
            "display_timestamp": "Time",
            "scan_id": "Scan ID",
            "decision": "Decision",
            "risk_level": "Risk",
            "barcode_type": "Barcode",
            "gtin": "GTIN",
            "sku_name": "SKU",
            "category": "Category",
            "parsed_expiry": "Expiry",
            "remaining_shelf_life_days": "Remaining Days",
            "ocr_confidence": "OCR Confidence",
            "extraction_source": "Source",
            "review_status": "Review",
            "reason": "Reason",
        }
    )
    st.dataframe(table, hide_index=True, use_container_width=True)


def prepare_scan_frame(scans: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(scans)
    df["timestamp_utc"] = pd.to_datetime(df["timestamp"], errors="coerce", utc=True)
    df["timestamp_local"] = df["timestamp_utc"].dt.tz_convert("Asia/Kolkata")
    df["display_timestamp"] = df["timestamp_local"].dt.strftime("%d %b %Y, %H:%M")
    df["scan_day"] = df["timestamp_local"].dt.date
    df["scan_date"] = df["timestamp_local"].dt.strftime("%d %b")
    df["scan_hour"] = df["timestamp_local"].dt.strftime("%d %b %H:00")
    df["decision"] = df["decision"].fillna("UNKNOWN")
    df["risk_level"] = df["risk_level"].fillna("UNKNOWN")
    df["barcode_type"] = df["barcode_type"].fillna("NONE")
    df["extraction_source"] = df["extraction_source"].fillna("UNKNOWN")
    df["review_status"] = df["review_status"].fillna("Unknown")
    df["operator_id"] = df["operator_id"].fillna("Unknown operator")
    df["sku_name"] = df["sku_name"].fillna("Unknown SKU")
    df["category"] = df["category"].fillna("Unknown")
    df["reason"] = df["reason"].fillna("No reason recorded")
    df["parsed_expiry"] = df["parsed_expiry"].fillna("N/A")
    df["gtin"] = df["gtin"].fillna("N/A")
    df["ocr_confidence"] = pd.to_numeric(df["ocr_confidence"], errors="coerce").fillna(0.0)
    df["remaining_shelf_life_days"] = pd.to_numeric(
        df["remaining_shelf_life_days"], errors="coerce"
    )
    return df.sort_values("timestamp_utc", ascending=False)


def decision_distribution_chart(df: pd.DataFrame) -> alt.Chart:
    chart_df = count_with_percent(df, "decision", DECISION_ORDER)
    max_count = max(int(chart_df["count"].max()), 1)
    bars = (
        alt.Chart(chart_df)
        .mark_bar(cornerRadiusEnd=3)
        .encode(
            y=alt.Y("decision:N", title=None, sort=DECISION_ORDER),
            x=alt.X("count:Q", title="Scans", scale=alt.Scale(domain=[0, max_count * 1.22])),
            color=decision_color("decision:N", legend=False),
            tooltip=[
                alt.Tooltip("decision:N", title="Decision"),
                alt.Tooltip("count:Q", title="Scans"),
                alt.Tooltip("percent:Q", title="Share", format=".1%"),
            ],
        )
        .properties(height=260)
    )
    labels = (
        alt.Chart(chart_df)
        .mark_text(align="left", dx=8, color="#d7dce2", fontSize=13)
        .encode(
            y=alt.Y("decision:N", sort=DECISION_ORDER),
            x="count:Q",
            text="label:N",
        )
    )
    return (bars + labels).configure_view(stroke=None)


def risk_distribution_chart(df: pd.DataFrame) -> alt.Chart:
    chart_df = count_with_percent(df, "risk_level", RISK_ORDER)
    return (
        alt.Chart(chart_df)
        .mark_arc(innerRadius=58, outerRadius=100)
        .encode(
            theta=alt.Theta("count:Q"),
            color=alt.Color(
                "risk_level:N",
                title="Risk",
                scale=alt.Scale(domain=RISK_ORDER, range=[RISK_COLORS[k] for k in RISK_ORDER]),
            ),
            tooltip=[
                alt.Tooltip("risk_level:N", title="Risk"),
                alt.Tooltip("count:Q", title="Scans"),
                alt.Tooltip("percent:Q", title="Share", format=".1%"),
            ],
        )
        .properties(height=260)
    )


def scan_trend_chart(df: pd.DataFrame) -> alt.Chart:
    trend = df.groupby(["scan_date", "decision"], dropna=False).size().reset_index(name="count")
    return (
        alt.Chart(trend)
        .mark_bar()
        .encode(
            x=alt.X("scan_date:N", title="Date", sort=list(df["scan_date"].dropna().unique())[::-1]),
            y=alt.Y("count:Q", title="Scans"),
            color=decision_color("decision:N"),
            tooltip=[
                alt.Tooltip("scan_date:N", title="Date"),
                alt.Tooltip("decision:N", title="Decision"),
                alt.Tooltip("count:Q", title="Scans"),
            ],
        )
        .properties(height=260)
    )


def shelf_life_chart(df: pd.DataFrame) -> alt.Chart | None:
    shelf = df.dropna(subset=["remaining_shelf_life_days"]).copy()
    if shelf.empty:
        return None
    summary = (
        shelf.groupby("category", dropna=False)
        .agg(
            avg_remaining=("remaining_shelf_life_days", "mean"),
            min_remaining=("remaining_shelf_life_days", "min"),
            scans=("scan_id", "count"),
        )
        .reset_index()
        .sort_values("avg_remaining", ascending=False)
    )
    bars = (
        alt.Chart(summary)
        .mark_bar(cornerRadiusEnd=3, color="#3367d6")
        .encode(
            y=alt.Y("category:N", title=None, sort="-x"),
            x=alt.X("avg_remaining:Q", title="Average remaining days"),
            tooltip=[
                alt.Tooltip("category:N", title="Category"),
                alt.Tooltip("avg_remaining:Q", title="Avg days", format=".1f"),
                alt.Tooltip("min_remaining:Q", title="Min days", format=".0f"),
                alt.Tooltip("scans:Q", title="Scans"),
            ],
        )
        .properties(height=250)
    )
    labels = (
        alt.Chart(summary)
        .mark_text(align="left", dx=6)
        .encode(y=alt.Y("category:N", sort="-x"), x="avg_remaining:Q", text=alt.Text("avg_remaining:Q", format=".0f"))
    )
    return bars + labels


def category_chart(df: pd.DataFrame) -> alt.Chart:
    chart_df = count_with_percent(df, "category").head(8)
    return horizontal_bar(chart_df, "category", "Scans", "#0f766e", height=250)


def exception_reason_chart(exceptions: pd.DataFrame) -> alt.Chart:
    reasons = (
        exceptions.groupby("reason", dropna=False)
        .size()
        .reset_index(name="count")
        .sort_values("count", ascending=False)
        .head(10)
    )
    return horizontal_bar(reasons, "reason", "Exceptions", "#8c1d18", height=330)


def source_chart(df: pd.DataFrame) -> alt.Chart:
    source_df = count_with_percent(df, "extraction_source").head(10)
    return horizontal_bar(source_df, "extraction_source", "Scans", "#5f6368", height=280)


def barcode_type_chart(df: pd.DataFrame) -> alt.Chart:
    barcode_df = count_with_percent(df, "barcode_type").head(10)
    return horizontal_bar(barcode_df, "barcode_type", "Scans", "#3367d6", height=280)


def mismatch_chart(df: pd.DataFrame) -> alt.Chart:
    mismatch_df = extract_json_value_counts(df, "mismatch_status")
    return horizontal_bar(mismatch_df, "mismatch_status", "Scans", "#9333ea", height=280)


def ocr_confidence_chart(df: pd.DataFrame) -> alt.Chart:
    return (
        alt.Chart(df)
        .mark_bar(color="#188038")
        .encode(
            x=alt.X("ocr_confidence:Q", bin=alt.Bin(maxbins=12), title="OCR confidence"),
            y=alt.Y("count():Q", title="Scans"),
            tooltip=[alt.Tooltip("count():Q", title="Scans")],
        )
        .properties(height=280)
    )


def ocr_by_decision_chart(df: pd.DataFrame) -> alt.Chart:
    return (
        alt.Chart(df)
        .mark_boxplot(extent="min-max")
        .encode(
            x=alt.X("decision:N", title=None, sort=DECISION_ORDER),
            y=alt.Y("ocr_confidence:Q", title="OCR confidence", scale=alt.Scale(domain=[0, 1])),
            color=decision_color("decision:N"),
            tooltip=[
                alt.Tooltip("decision:N", title="Decision"),
                alt.Tooltip("ocr_confidence:Q", title="OCR confidence", format=".2f"),
            ],
        )
        .properties(height=280)
    )


def operator_daily_count_chart(day_df: pd.DataFrame) -> alt.Chart:
    counts = (
        day_df.groupby("operator_id", dropna=False)
        .size()
        .reset_index(name="count")
        .sort_values("count", ascending=False)
    )
    return horizontal_bar(counts, "operator_id", "Scans", "#0f766e", height=280)


def operator_decision_chart(operator_df: pd.DataFrame) -> alt.Chart:
    chart_df = count_with_percent(operator_df, "decision", DECISION_ORDER)
    return (
        alt.Chart(chart_df)
        .mark_arc(innerRadius=56, outerRadius=100)
        .encode(
            theta=alt.Theta("count:Q"),
            color=decision_color("decision:N"),
            tooltip=[
                alt.Tooltip("decision:N", title="Decision"),
                alt.Tooltip("count:Q", title="Scans"),
                alt.Tooltip("percent:Q", title="Share", format=".1%"),
            ],
        )
        .properties(height=280)
    )


def horizontal_bar(
    df: pd.DataFrame,
    category_col: str,
    x_title: str,
    color: str,
    height: int,
) -> alt.Chart:
    bars = (
        alt.Chart(df)
        .mark_bar(cornerRadiusEnd=3, color=color)
        .encode(
            y=alt.Y(f"{category_col}:N", title=None, sort="-x"),
            x=alt.X("count:Q", title=x_title),
            tooltip=[
                alt.Tooltip(f"{category_col}:N", title=category_col.replace("_", " ").title()),
                alt.Tooltip("count:Q", title=x_title),
            ],
        )
        .properties(height=height)
    )
    labels = (
        alt.Chart(df)
        .mark_text(align="left", dx=6)
        .encode(y=alt.Y(f"{category_col}:N", sort="-x"), x="count:Q", text="count:Q")
    )
    return bars + labels


def count_with_percent(
    df: pd.DataFrame,
    column: str,
    ordered_values: list[str] | None = None,
) -> pd.DataFrame:
    counts = df.groupby(column, dropna=False).size().reset_index(name="count")
    if ordered_values is not None:
        counts = (
            pd.DataFrame({column: ordered_values})
            .merge(counts, on=column, how="left")
            .fillna({"count": 0})
        )
        counts["count"] = counts["count"].astype(int)
    counts = counts.sort_values("count", ascending=False) if ordered_values is None else counts
    total = counts["count"].sum()
    counts["percent"] = counts["count"] / total if total else 0
    counts["label"] = counts.apply(lambda row: f"{row['count']} ({row['percent']:.0%})", axis=1)
    return counts


def extract_json_value_counts(df: pd.DataFrame, key: str) -> pd.DataFrame:
    values = []
    for raw in df.get("extraction_json", []):
        value = "UNKNOWN"
        try:
            import json

            data = json.loads(raw or "{}")
            value = data.get("extracted", {}).get(key) or "UNKNOWN"
        except Exception:
            value = "UNKNOWN"
        values.append(value)
    temp = pd.DataFrame({key: values})
    return count_with_percent(temp, key)


def decision_color(field: str, legend: bool | None = None) -> alt.Color:
    return alt.Color(
        field,
        title="Decision",
        legend=None if legend is False else alt.Legend(title="Decision"),
        scale=alt.Scale(
            domain=DECISION_ORDER,
            range=[DECISION_COLORS[decision] for decision in DECISION_ORDER],
        ),
    )


if __name__ == "__main__":
    main()
