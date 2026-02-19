"""MCP server for Dropbox — OAuth2, cursor-based polling, semantic search."""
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

server = Server("dropbox-server")
_COLLECTION = "dropbox_docs"


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="search_dropbox",
            description="Semantic search across indexed Dropbox files",
            inputSchema={
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        ),
        Tool(
            name="get_dropbox_status",
            description="Return Dropbox sync status and indexed doc count",
            inputSchema={"type": "object", "properties": {}},
        ),
        Tool(
            name="trigger_dropbox_sync",
            description="Force an immediate Dropbox sync",
            inputSchema={"type": "object", "properties": {}},
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    if name == "search_dropbox":
        query = arguments.get("query", "")
        results = vs.query(_COLLECTION, query, n=5)
        text = "\n\n".join(
            f"[{r['metadata'].get('filename', 'unknown')}]\n{r['text']}" for r in results
        ) or "No results found."
        return [TextContent(type="text", text=text)]

    if name == "get_dropbox_status":
        count = vs.doc_count(_COLLECTION)
        return [TextContent(type="text", text=f"dropbox_docs: {count} indexed chunks")]

    if name == "trigger_dropbox_sync":
        try:
            from indexers.dropbox_indexer import sync_dropbox
            sync_dropbox()
            count = vs.doc_count(_COLLECTION)
            return [TextContent(type="text", text=f"Sync complete. dropbox_docs: {count} chunks")]
        except Exception as exc:
            return [TextContent(type="text", text=f"Sync error: {exc}")]

    return [TextContent(type="text", text=f"Unknown tool: {name}")]


if __name__ == "__main__":
    asyncio.run(stdio_server(server))
