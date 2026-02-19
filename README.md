# FAQ Assistant — Local AI Chatbot

A fully local, zero-cost FAQ chatbot powered by **Ollama** (local LLM) and **MCP** (Model Context Protocol).
Ask natural-language questions and get answers pulled dynamically from your own data sources.

## Features

- **100% free & local** — no API keys, no cloud AI, no subscriptions
- **Multiple data sources** — PostgreSQL, CSV files, Gmail, Google Drive, Dropbox
- **Fully automatic sync** — drop a CSV in the folder and it's indexed instantly; cloud sources poll every 5 min
- **Modular** — add a new data source in 4 steps
- **Source attribution** — every answer shows where the information came from

## Architecture

```
User → Streamlit UI → Query Router
                          ├── RAG (ChromaDB + nomic-embed-text) ← CSV, Drive, Gmail, Dropbox
                          └── SQL (live query) ← PostgreSQL
                                    ↓
                              Ollama mistral → Answer
```

## Prerequisites

| Tool | Install |
|------|---------|
| [Ollama](https://ollama.com) | Download & install, runs in system tray |
| Python 3.11+ (Anaconda recommended) | `conda create -n qa2 python=3.11` |
| PostgreSQL (optional) | Install if using DB source |

## Quick Start

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Pull Ollama models (one-time, ~4.4 GB total)
```bash
ollama pull mistral
ollama pull nomic-embed-text
```

### 3. Configure your connections
Copy `.env.example` to `.env` and fill in your credentials:
```bash
cp .env.example .env
```

Edit `.env`:
```
POSTGRES_DSN=postgresql://user:password@localhost:5432/mydb
DROPBOX_APP_KEY=your_key
DROPBOX_APP_SECRET=your_secret
DROPBOX_REFRESH_TOKEN=your_token
```

### 4. One-time OAuth setup (Google Drive + Gmail)
```bash
# Download credentials.json from Google Cloud Console first
# (APIs & Services → Credentials → Create OAuth 2.0 Client ID → Desktop app)
# Enable "Google Drive API" and "Gmail API" in Google Cloud Console
python auth/google_auth.py   # Opens browser → click Allow → done
```

### 5. One-time Dropbox auth
```bash
python auth/dropbox_auth.py  # Opens browser → click Allow → done
```

### 6. Start the app
**Windows (double-click):**
```
startup.bat
```
**Or via terminal:**
```bash
streamlit run frontend/app.py
```

Open your browser at **http://localhost:8501**

## Using CSV Files (Fully Automatic)

Just drop any `.csv` file into the `data/csv/` folder.
It is **automatically detected, parsed, and indexed within seconds** — no upload button, no restart needed.
Edit the file → it re-indexes. Delete the file → it's removed from search.

## Adding a New Data Source

1. Create `mcp_servers/newsource_server.py` (copy from `mcp_servers/base_server.py`)
2. Create `indexers/newsource_indexer.py`
3. Add 3 lines to `core/mcp_client.py` → `SERVER_CONFIGS`
4. Add 1 job to `schedulers/sync_scheduler.py`

The Status dashboard and Settings page auto-discover the new source.

## Pages

| Page | URL | Purpose |
|------|-----|---------|
| Chat | / | Ask questions, see answers with source attribution |
| Settings | /Settings | Configure DB, OAuth, LLM model, sync interval |
| Status | /Status | MCP server health, doc counts, force-sync buttons |

## Models

| Model | Size | Role |
|-------|------|------|
| `mistral` | ~4.1 GB | LLM — generates answers |
| `nomic-embed-text` | ~274 MB | Embeddings — powers semantic search |
| `llama3.2` (optional) | ~2.0 GB | Faster alternative LLM |

Switch models anytime in **Settings → LLM**.

## Project Structure

```
Q&A2/
├── frontend/        → Streamlit UI (Chat, Settings, Status pages)
├── core/            → RAG engine, LLM client, query router, MCP client
├── mcp_servers/     → One MCP server per data source
├── indexers/        → Parse + chunk + embed each source type
├── auth/            → OAuth2 flows (Google, Dropbox)
├── schedulers/      → APScheduler background sync jobs
├── config/          → settings.toml, OAuth token storage
├── data/
│   ├── csv/         ← DROP CSV FILES HERE
│   └── chroma_db/   ← Vector store (auto-managed)
├── .env             ← Your secrets (never commit)
└── startup.bat      ← One-click Windows launcher
```

## Troubleshooting

**Ollama not responding:** Make sure the Ollama tray app is running (check system tray).

**asyncio error on Windows:** Already handled — `nest_asyncio` and `WindowsProactorEventLoopPolicy` are set in `core/mcp_client.py`.

**psycopg2 install fails:** The project uses `psycopg2-binary` which includes pre-built Windows binaries.

**Google auth fails:** Ensure you enabled both "Google Drive API" and "Gmail API" in Google Cloud Console, and that your OAuth app is set to "Desktop application" type.

**Python 3.13 compatibility issues:** Use `conda create -n qa2 python=3.11` for maximum compatibility.
