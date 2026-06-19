from __future__ import annotations

import html
from pathlib import Path

import streamlit as st


ROOT_DIR = Path(__file__).resolve().parents[1]
LOGO_PATH = ROOT_DIR / "assets" / "pustira-logo.png"
PRODUCT_NAME = "Varenya"
COMPANY_NAME = "Pustira"
COMPANY_LEGAL_NAME = "Pustira Marketing LLP"
COMPANY_SITE = "https://pustiramarketing.com"
BRAND_TAGLINE = "Machine-verified inwarding for food, dairy, and beverage safety."


def page_title(title: str | None = None) -> str:
    if title:
        return f"{PRODUCT_NAME} | {title}"
    return f"{PRODUCT_NAME} by {COMPANY_NAME}"


def render_sidebar_brand() -> None:
    with st.sidebar:
        logo_html = ""
        if LOGO_PATH.exists():
            logo_html = f'<img class="sidebar-logo" src="data:image/png;base64,{_logo_base64()}" />'
        st.markdown(
            f"""
            <div class="sidebar-brand">
              <div class="sidebar-brand-row">
                {logo_html}
                <div>
                  <div class="sidebar-product">{_escape(PRODUCT_NAME)}</div>
                  <div class="sidebar-company">by {_escape(COMPANY_NAME)}</div>
                </div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def inject_brand_styles() -> None:
    st.markdown(
        """
        <style>
        :root {
            --pustira-green: #10a700;
            --pustira-yellow: #f6b700;
            --pustira-cyan: #3fd9dc;
            --varenya-surface: rgba(255,255,255,0.035);
            --varenya-border: rgba(255,255,255,0.12);
        }
        section[data-testid="stSidebar"] > div {
            padding-top: 0.8rem;
            padding-right: 0.65rem;
            padding-left: 0.75rem;
            padding-bottom: 7.25rem;
        }
        section[data-testid="stSidebar"] [data-testid="stSidebarNav"] {
            padding-right: 0.25rem;
        }
        section[data-testid="stSidebar"] [data-testid="stSidebarNav"] ul {
            padding-right: 0.25rem;
        }
        section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a {
            padding-right: 0.45rem;
            border-radius: 8px;
        }
        .sidebar-brand {
            position: fixed;
            bottom: 1rem;
            left: 1rem;
            width: 13.5rem;
            margin: 0;
            padding: 0.85rem 0 0 0;
            border-top: 1px solid rgba(255,255,255,0.10);
            z-index: 2;
        }
        .sidebar-brand-row {
            display: flex;
            align-items: center;
            gap: 0.65rem;
        }
        .sidebar-logo {
            width: 3.35rem;
            height: auto;
            display: block;
            flex: 0 0 auto;
        }
        .sidebar-product {
            color: rgba(255,255,255,0.96);
            font-size: 1.1rem;
            font-weight: 800;
            line-height: 1.1;
        }
        .sidebar-company {
            color: var(--pustira-yellow);
            font-size: 0.78rem;
            font-weight: 700;
            margin-top: 0.15rem;
        }
        .stButton > button[kind="primary"] {
            background: #0b8f00;
            border-color: #0b8f00;
        }
        .stButton > button[kind="primary"]:hover {
            background: #10a700;
            border-color: #10a700;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _logo_base64() -> str:
    import base64

    return base64.b64encode(LOGO_PATH.read_bytes()).decode("ascii")


def _escape(value: object) -> str:
    return html.escape(str(value))
