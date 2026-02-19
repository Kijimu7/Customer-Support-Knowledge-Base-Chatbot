"""Status page — MCP server health, doc counts, force-sync buttons."""
from __future__ import annotations

import sys
import time
from pathlib import Path

_ROOT = Path(__file__).parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import streamlit as st

st.set_page_config(page_title="Status — FAQ Assistant", page_icon="📊", layout="wide")

from frontend.app import init_system
mcp = init_system()

from core.vector_store import doc_count
from core.mcp_client import ping_server, call_tool


# ---------------------------------------------------------------------------
# Server definitions
# ---------------------------------------------------------------------------

SERVERS = [
    {
        "name": "csv",
        "label": "CSV Files",
        "icon": "📄",
        "collection": "csv_docs",
        "sync_tool": None,  # watchdog-driven, no manual sync needed
    },
    {
        "name": "postgres",
        "label": "PostgreSQL",
        "icon": "🐘",
        "collection": None,
        "sync_tool": None,
    },
    {
        "name": "gdrive",
        "label": "Google Drive",
        "icon": "📁",
        "collection": "gdrive_docs",
        "sync_tool": "trigger_gdrive_sync",
    },
    {
        "name": "gmail",
        "label": "Gmail",
        "icon": "📧",
        "collection": "gmail_docs",
        "sync_tool": "trigger_gmail_sync",
    },
    {
        "name": "dropbox",
        "label": "Dropbox",
        "icon": "📦",
        "collection": "dropbox_docs",
        "sync_tool": "trigger_dropbox_sync",
    },
]


# ---------------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------------

st.title("📊 System Status")

# Auto-refresh toggle
col_title, col_refresh = st.columns([4, 1])
with col_refresh:
    auto_refresh = st.checkbox("Auto-refresh (30s)", value=False)

st.divider()

cols = st.columns(len(SERVERS))

for col, srv in zip(cols, SERVERS):
    with col:
        status = ping_server(srv["name"])
        healthy = status.get("healthy", False)

        badge = "🟢 Online" if healthy else "🔴 Offline"
        st.markdown(f"### {srv['icon']} {srv['label']}")
        st.markdown(badge)

        if srv["collection"]:
            count = doc_count(srv["collection"])
            st.metric("Indexed chunks", count)
        else:
            st.caption("Live queries (no index)")

        last = status.get("last_check", "—")
        st.caption(f"Last check: {last[:19] if last else '—'}")

        if not healthy:
            err = status.get("error", "Unknown error")
            st.error(err[:100], icon="⚠️")

        if srv["sync_tool"]:
            if st.button(f"Force Sync", key=f"sync_{srv['name']}"):
                with st.spinner(f"Syncing {srv['label']}..."):
                    try:
                        result = call_tool(srv["name"], srv["sync_tool"], {})
                        st.success(str(result)[:200])
                    except Exception as exc:
                        st.error(f"Sync failed: {exc}")

st.divider()

# Collection summary table
st.subheader("Vector Store Collections")
collection_data = []
for srv in SERVERS:
    if srv["collection"]:
        collection_data.append({
            "Collection": srv["collection"],
            "Source": srv["label"],
            "Chunks": doc_count(srv["collection"]),
        })

if collection_data:
    st.table(collection_data)

# Auto-refresh logic
if auto_refresh:
    time.sleep(30)
    st.rerun()
