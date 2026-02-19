"""Shared MCP server base — all servers import and run this."""
from __future__ import annotations

import asyncio
import sys

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from mcp.server import Server
from mcp.server.stdio import stdio_server


def run_server(server: Server) -> None:
    """Run a MCP server over stdio (blocking)."""
    asyncio.run(stdio_server(server))
