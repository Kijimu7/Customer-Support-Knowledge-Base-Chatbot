"""MCP server for CSV files — watchdog auto-index + search tools."""
from __future__ import annotations

import sys
import threading
from pathlib import Path

# Windows asyncio fix
import asyncio
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent
from loguru import logger
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from core import vector_store as vs

_ROOT = Path(__file__).parents[1]
_CSV_DIR = _ROOT / "data" / "csv"
_COLLECTION = "csv_docs"

server = Server("csv-server")


# ---------------------------------------------------------------------------
# Watchdog handler
# ---------------------------------------------------------------------------

class _CSVHandler(FileSystemEventHandler):
    def on_created(self, event):
        if not event.is_directory and event.src_path.endswith(".csv"):
            _index(event.src_path)

    def on_modified(self, event):
        if not event.is_directory and event.src_path.endswith(".csv"):
            _index(event.src_path)

    def on_deleted(self, event):
        if not event.is_directory and event.src_path.endswith(".csv"):
            vs.delete_by_source(_COLLECTION, event.src_path)
            logger.info(f"Removed '{event.src_path}' from index")


def _index(path: str) -> None:
    """Delegate to csv_indexer."""
    try:
        from indexers.csv_indexer import index_csv_file
        index_csv_file(path)
    except Exception as exc:
        logger.error(f"Failed to index {path}: {exc}")


def _start_watcher() -> None:
    _CSV_DIR.mkdir(parents=True, exist_ok=True)
    # Index any existing CSVs on startup
    for csv_file in _CSV_DIR.glob("*.csv"):
        _index(str(csv_file))

    observer = Observer()
    observer.schedule(_CSVHandler(), str(_CSV_DIR), recursive=False)
    observer.daemon = True
    observer.start()
    logger.info(f"Watching {_CSV_DIR} for CSV changes")


# ---------------------------------------------------------------------------
# MCP tools
# ---------------------------------------------------------------------------

@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="search_csv",
            description="Semantic search across all indexed CSV files",
            inputSchema={
                "type": "object",
                "properties": {"query": {"type": "string", "description": "Search query"}},
                "required": ["query"],
            },
        ),
        Tool(
            name="list_csv_files",
            description="List all CSV files currently being watched",
            inputSchema={"type": "object", "properties": {}},
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    if name == "search_csv":
        query = arguments.get("query", "")
        results = vs.query(_COLLECTION, query, n=5)
        text = "\n\n".join(
            f"[{r['metadata'].get('filename', 'unknown')}]\n{r['text']}" for r in results
        ) or "No results found."
        return [TextContent(type="text", text=text)]

    elif name == "list_csv_files":
        files = [str(f) for f in _CSV_DIR.glob("*.csv")]
        count = vs.doc_count(_COLLECTION)
        text = f"CSV files: {files}\nIndexed chunks: {count}"
        return [TextContent(type="text", text=text)]

    return [TextContent(type="text", text=f"Unknown tool: {name}")]


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    _start_watcher_thread = threading.Thread(target=_start_watcher, daemon=True)
    _start_watcher_thread.start()
    asyncio.run(stdio_server(server))
