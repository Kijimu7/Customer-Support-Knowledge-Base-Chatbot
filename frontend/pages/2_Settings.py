"""Settings page — configure all data source connections via UI."""
from __future__ import annotations

import os
import sys
from pathlib import Path

_ROOT = Path(__file__).parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import streamlit as st
import toml
from dotenv import dotenv_values, set_key

st.set_page_config(page_title="Settings — FAQ Assistant", page_icon="⚙️", layout="wide")

_ENV_FILE = _ROOT / ".env"
_SETTINGS_FILE = _ROOT / "config" / "settings.toml"


def _load_env() -> dict:
    if _ENV_FILE.exists():
        return dict(dotenv_values(str(_ENV_FILE)))
    return {}


def _save_env(key: str, value: str) -> None:
    set_key(str(_ENV_FILE), key, value)


def _load_settings() -> dict:
    return toml.load(_SETTINGS_FILE)


def _save_settings(settings: dict) -> None:
    with open(_SETTINGS_FILE, "w") as f:
        toml.dump(settings, f)


# ---------------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------------

st.title("⚙️ Settings")

env = _load_env()
settings = _load_settings()

tab_pg, tab_google, tab_dropbox, tab_llm, tab_csv = st.tabs(
    ["PostgreSQL", "Google (Drive + Gmail)", "Dropbox", "LLM & Sync", "CSV Files"]
)

# ── PostgreSQL ──────────────────────────────────────────────────────────────
with tab_pg:
    st.subheader("PostgreSQL Connection")
    current_dsn = env.get("POSTGRES_DSN", "")
    st.markdown("Enter your connection string, e.g. `postgresql://user:password@localhost:5432/mydb`")
    dsn = st.text_input("Connection string (DSN)", value=current_dsn, type="password")

    col1, col2 = st.columns([1, 3])
    with col1:
        if st.button("Save", key="pg_save"):
            _save_env("POSTGRES_DSN", dsn)
            st.success("Saved to .env")

    with col2:
        if st.button("Test Connection", key="pg_test"):
            if not dsn:
                st.error("No DSN configured.")
            else:
                try:
                    import psycopg2
                    conn = psycopg2.connect(dsn)
                    conn.close()
                    st.success("Connection successful!")
                except Exception as exc:
                    st.error(f"Connection failed: {exc}")

# ── Google ───────────────────────────────────────────────────────────────────
with tab_google:
    st.subheader("Google Drive & Gmail")
    creds_file = _ROOT / "config" / "google_credentials.json"
    token_file = _ROOT / "config" / "token_store" / "google_token.json"

    st.markdown(
        "**Step 1:** Upload your `credentials.json` from Google Cloud Console.  \n"
        "*(APIs & Services → Credentials → OAuth 2.0 Client ID → Desktop app)*  \n"
        "Enable **Google Drive API** and **Gmail API** first."
    )
    uploaded = st.file_uploader("Upload credentials.json", type="json")
    if uploaded:
        creds_file.parent.mkdir(parents=True, exist_ok=True)
        creds_file.write_bytes(uploaded.read())
        st.success(f"Saved to {creds_file}")

    st.markdown("**Step 2:** Authorize (opens browser once)")
    if creds_file.exists():
        if st.button("Authorize Google Account"):
            try:
                # Remove old token to force fresh flow
                if token_file.exists():
                    token_file.unlink()
                from auth.google_auth import get_credentials
                get_credentials()
                st.success("Authorization successful! Token saved.")
            except Exception as exc:
                st.error(f"Authorization failed: {exc}")
    else:
        st.info("Upload credentials.json first.")

    if token_file.exists():
        st.success(f"Token file exists: {token_file.name}")
    else:
        st.warning("Not yet authorized.")

# ── Dropbox ──────────────────────────────────────────────────────────────────
with tab_dropbox:
    st.subheader("Dropbox")
    st.markdown(
        "Create an app at [dropbox.com/developers/apps](https://www.dropbox.com/developers/apps)  \n"
        "Set permissions: `files.content.read`, `files.metadata.read`"
    )

    app_key = st.text_input("App Key", value=env.get("DROPBOX_APP_KEY", ""))
    app_secret = st.text_input("App Secret", value=env.get("DROPBOX_APP_SECRET", ""), type="password")

    col1, col2 = st.columns(2)
    with col1:
        if st.button("Save Keys"):
            _save_env("DROPBOX_APP_KEY", app_key)
            _save_env("DROPBOX_APP_SECRET", app_secret)
            st.success("Saved to .env")

    token_file = _ROOT / "config" / "token_store" / "dropbox_token.json"
    with col2:
        if st.button("Authorize Dropbox"):
            if not app_key or not app_secret:
                st.error("Save App Key and Secret first.")
            else:
                st.info(
                    "Run `python auth/dropbox_auth.py` in a terminal to complete Dropbox authorization "
                    "(requires interactive browser input)."
                )

    if token_file.exists():
        st.success("Dropbox token file exists.")
    else:
        st.warning("Not yet authorized. Run auth/dropbox_auth.py")

# ── LLM & Sync ───────────────────────────────────────────────────────────────
with tab_llm:
    st.subheader("LLM Model")
    model_options = ["mistral", "llama3.2", "phi3", "gemma2"]
    current_model = settings.get("llm", {}).get("model", "mistral")
    selected_model = st.selectbox(
        "Ollama model for answers",
        model_options,
        index=model_options.index(current_model) if current_model in model_options else 0,
    )

    st.subheader("Sync Interval")
    current_interval = settings.get("sync", {}).get("interval_minutes", 5)
    interval = st.slider("Cloud sync interval (minutes)", 1, 60, current_interval)

    if st.button("Save LLM & Sync Settings"):
        settings["llm"]["model"] = selected_model
        settings["sync"]["interval_minutes"] = interval
        _save_settings(settings)
        st.success("Settings saved. Restart the app to apply model changes.")
        st.info(
            f"To pull the selected model: `ollama pull {selected_model}`"
        )

# ── CSV Files ─────────────────────────────────────────────────────────────────
with tab_csv:
    st.subheader("CSV Files")

    csv_dir = _ROOT / "data" / "csv"
    csv_dir.mkdir(parents=True, exist_ok=True)

    from core.vector_store import doc_count
    indexed_count = doc_count("csv_docs")
    st.info(f"Total indexed chunks in ChromaDB: **{indexed_count}**")

    st.divider()

    # ── Existing files ───────────────────────────────────────────────────────
    st.markdown("### Files in `data/csv/`")
    csv_files = sorted(csv_dir.glob("*.csv"))

    if not csv_files:
        st.info("No CSV files found in `data/csv/`.")
    else:
        for f in csv_files:
            size_mb = f.stat().st_size / (1024 * 1024)
            st.markdown(f"**`{f.name}`** — {size_mb:.1f} MB")

            col1, col2, col3 = st.columns(3)

            # Create sample
            with col1:
                sample_rows = st.number_input(
                    "Sample rows", min_value=50, max_value=5000, value=200, step=50,
                    key=f"sample_rows_{f.name}"
                )
                if st.button("Create sample & index", key=f"sample_{f.name}"):
                    import pandas as pd
                    sample_path = csv_dir / f"sample_{f.stem}.csv"
                    with st.spinner(f"Creating {sample_rows}-row sample..."):
                        try:
                            df = pd.read_csv(str(f), dtype=str, nrows=sample_rows).fillna("")
                            df.to_csv(str(sample_path), index=False)
                            st.success(f"Saved sample: {sample_path.name}")
                        except Exception as exc:
                            st.error(f"Failed to create sample: {exc}")
                    with st.spinner(f"Indexing sample..."):
                        try:
                            from indexers.csv_indexer import index_csv_file
                            count = index_csv_file(str(sample_path))
                            st.success(f"Indexed {count} chunks from {sample_path.name}")
                        except Exception as exc:
                            st.error(f"Indexing failed: {exc}")
                            st.info("Make sure Ollama is running: `ollama serve`")

            # Index full file
            with col2:
                if size_mb > 100:
                    st.warning(f"Large file ({size_mb:.0f} MB) — use sample instead")
                else:
                    if st.button("Index full file", key=f"index_{f.name}"):
                        with st.spinner(f"Indexing {f.name}..."):
                            try:
                                from indexers.csv_indexer import index_csv_file
                                count = index_csv_file(str(f))
                                st.success(f"Indexed {count} chunks")
                            except Exception as exc:
                                st.error(f"Failed: {exc}")

            st.divider()

    # ── Upload small CSV ─────────────────────────────────────────────────────
    st.markdown("### Upload a small CSV (under 200 MB)")
    st.caption("For large files already on disk, use 'Create sample & index' above.")
    uploaded_csv = st.file_uploader("Choose a CSV file", type="csv", key="csv_upload")

    if uploaded_csv is not None:
        save_path = csv_dir / uploaded_csv.name
        save_path.write_bytes(uploaded_csv.read())
        st.success(f"Saved: {uploaded_csv.name}")
        with st.spinner(f"Indexing {uploaded_csv.name}..."):
            try:
                from indexers.csv_indexer import index_csv_file
                count = index_csv_file(str(save_path))
                st.success(f"Indexed {count} chunks from {uploaded_csv.name}")
            except Exception as exc:
                st.error(f"Indexing failed: {exc}")
                st.info("Make sure Ollama is running: `ollama serve`")
