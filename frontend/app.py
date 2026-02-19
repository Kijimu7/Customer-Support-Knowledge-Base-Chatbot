"""Streamlit entry point — initialises MCP client and scheduler once."""
from __future__ import annotations

import sys
from pathlib import Path

# Ensure project root is on sys.path so all imports work
_ROOT = Path(__file__).parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import streamlit as st

st.set_page_config(
    page_title="FAQ Assistant",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource(show_spinner="Initialising FAQ Assistant...")
def init_system():
    """Start MCP client and background scheduler exactly once."""
    from core.mcp_client import MCPClient
    from schedulers.sync_scheduler import start_scheduler

    mcp = MCPClient()
    # MCP servers are spawned on-demand per call; just verify configs exist
    try:
        mcp.start_all()
    except Exception as e:
        st.warning(f"Some MCP servers could not be reached at startup: {e}")

    start_scheduler()
    return mcp


# Initialise on every page load (cached, so runs only once per session)
init_system()

# ---------------------------------------------------------------------------
# Landing page / redirect to Chat
# ---------------------------------------------------------------------------

st.title("🤖 FAQ Assistant")
st.markdown(
    """
Welcome to your **local, zero-cost FAQ chatbot**.

Use the sidebar to navigate:
- **Chat** — Ask questions about your data
- **Settings** — Configure data sources
- **Status** — View MCP server health

**Quick start:** Drop a `.csv` file into `data/csv/` and ask a question in Chat.
"""
)

st.info("Select **Chat** from the sidebar to get started.")
