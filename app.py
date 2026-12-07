"""Dashboard Proyek – 360° Spatial / Gallery / Documents (Glass UI).

Jalankan lokal :  streamlit run app.py
Deploy         :  push ke GitHub → https://share.streamlit.io → pilih app.py
"""
from __future__ import annotations

import hmac
import io
import json
from datetime import date
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components
from PIL import Image, ImageDraw

import storage as sto


def _check_admin_param() -> bool:
    """Cek parameter URL ?admin=1 atau ?admin=true."""
    val = str(st.query_params.get("admin", "")).lower().strip()
    return ("admin" in st.query_params) and val not in ("0", "false", "no")


ADMIN_MODE = _check_admin_param()

st.set_page_config(
    page_title="Project Dashboard – 360° Spatial",
    page_icon="🏗️",
    layout="wide",
    initial_sidebar_state="expanded" if ADMIN_MODE else "collapsed",
)

ROOT = Path(__file__).parent

# ───────────────────────── tampilan fullscreen ─────────────────────────
st.markdown(
    """
<style>
html, body, .stApp { background:#0b1220 !important; }
header[data-testid="stHeader"] { background:transparent !important; z-index:1000002 !important; height:2.6rem; }
header[data-testid="stHeader"] * { color:#fff !important; }
[data-testid="stDecoration"], [data-testid="stMainMenu"], [data-testid="stAppDeployButton"],
[data-testid="stToolbarActions"], [data-testid="stStatusWidget"], #MainMenu, footer { display:none !important; }
header[data-testid="stHeader"], [data-testid="stToolbar"] { pointer-events:none !important; }
[data-testid="stExpandSidebarButton"] {
    pointer-events:auto !important; position:fixed !important; right:16px; bottom:16px; left:auto !important; top:auto !important;
    width:46px; height:46px; border-radius:50% !important; background:rgba(255,255,255,.16) !important;
    border:1px solid rgba(255,255,255,.32) !important; backdrop-filter:blur(18px) saturate(180%);
    -webkit-backdrop-filter:blur(18px) saturate(180%); box-shadow:0 8px 30px rgba(0,0,0,.3);
    display:flex !important; align-items:center; justify-content:center; z-index:1000003 !important; }
[data-testid="stExpandSidebarButton"] * { color:#fff !important; }
@media (max-width:700px){ [data-testid="stExpandSidebarButton"]{ left:10px !important; right:auto !important; top:190px !important; bottom:auto !important; width:40px; height:40px; } }
[data-testid="stMainBlockContainer"], .block-container, [data-testid="stMain"] > div {
    padding:0 !important; max-width:100% !important; }
[data-testid="stMain"]
