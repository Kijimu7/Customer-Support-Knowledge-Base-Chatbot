"""MCP server for Google Drive — OAuth2, cursor-based polling, semantic search."""
from __future__ import annotations

import asyncio
import sys

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent
from loguru import logger

from core import vector_store as vs

server = Server("gdrive-server")
_COLLECTION = "gdrive_docs"


def _get_creds():
    from auth.google_auth import get_credentials
    return get_credentials()


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="search_gdrive",
            description="Semantic search across indexed Google Drive documents",
            inputSchema={
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        ),
        Tool(
            name="get_gdrive_status",
            description="Return Google Drive sync status and indexed doc count",
            inputSchema={"type": "object", "properties": {}},
        ),
        Tool(
            name="trigger_gdrive_sync",
            description="Force an immediate Google Drive sync",
            inputSchema={"type": "object", "properties": {}},
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    if name == "search_gdrive":
        query = arguments.get("query", "")
        results = vs.query(_COLLECTION, query, n=5)
        text = "\n\n".join(
            f"[{r['metadata'].get('filename', 'unknown')}]\n{r['text']}" for r in results
        ) or "No results found."
        return [TextContent(type="text", text=text)]

    if name == "get_gdrive_status":
        count = vs.doc_count(_COLLECTION)
        return [TextContent(type="text", text=f"gdrive_docs: {count} indexed chunks")]

    if name == "trigger_gdrive_sync":
        try:
            from indexers.gdrive_indexer import sync_gdrive
            sync_gdrive()
            count = vs.doc_count(_COLLECTION)
            return [TextContent(type="text", text=f"Sync complete. gdrive_docs: {count} chunks")]
        except Exception as exc:
            return [TextContent(type="text", text=f"Sync error: {exc}")]

    return [TextContent(type="text", text=f"Unknown tool: {name}")]


if __name__ == "__main__":
    asyncio.run(stdio_server(server))
