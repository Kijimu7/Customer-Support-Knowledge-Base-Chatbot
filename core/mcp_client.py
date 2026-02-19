"""MCP client — spawns and communicates with all MCP server subprocesses via stdio."""
from __future__ import annotations

import asyncio
import sys
from datetime import datetime
from typing import Any

# Windows asyncio fix — must be before any other asyncio usage
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

import nest_asyncio
nest_asyncio.apply()

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from loguru import logger

# Map server name → module path (run as `python -m mcp_servers.X`)
SERVER_CONFIGS: dict[str, StdioServerParameters] = {
    "csv": StdioServerParameters(
        command="python",
        args=["-m", "mcp_servers.csv_server"],
    ),
    "postgres": StdioServerParameters(
        command="python",
        args=["-m", "mcp_servers.postgres_server"],
    ),
    "gdrive": StdioServerParameters(
        command="python",
        args=["-m", "mcp_servers.gdrive_server"],
    ),
    "gmail": StdioServerParameters(
        command="python",
        args=["-m", "mcp_servers.gmail_server"],
    ),
    "dropbox": StdioServerParameters(
        command="python",
        args=["-m", "mcp_servers.dropbox_server"],
    ),
}


async def _call_tool_async(
    server_params: StdioServerParameters,
    tool_name: str,
    tool_args: dict[str, Any],
) -> Any:
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(tool_name, tool_args)
            return result


def call_tool(server: str, tool: str, args: dict[str, Any] | None = None) -> Any:
    """Call an MCP tool on a named server synchronously."""
    params = SERVER_CONFIGS.get(server)
    if params is None:
        raise ValueError(f"Unknown MCP server: {server!r}")
    loop = asyncio.get_event_loop()
    return loop.run_until_complete(_call_tool_async(params, tool, args or {}))


def ping_server(name: str) -> dict[str, Any]:
    """Check if a server is healthy. Returns status dict."""
    try:
        if name == "csv":
            result = call_tool(name, "list_csv_files", {})
        elif name == "postgres":
            result = call_tool(name, "get_schema", {})
        elif name == "gdrive":
            result = call_tool(name, "get_gdrive_status", {})
        elif name == "gmail":
            result = call_tool(name, "get_gmail_status", {})
        elif name == "dropbox":
            result = call_tool(name, "get_dropbox_status", {})
        else:
            result = None
        return {"healthy": True, "last_check": datetime.now().isoformat(), "detail": str(result)[:200]}
    except Exception as exc:
        return {"healthy": False, "last_check": datetime.now().isoformat(), "error": str(exc)[:200]}


class MCPClient:
    """Manages all MCP server connections."""

    def __init__(self) -> None:
        self._status: dict[str, dict[str, Any]] = {}

    def start_all(self) -> None:
        """Ping all servers to verify they are reachable."""
        for name in SERVER_CONFIGS:
            logger.info(f"Pinging MCP server: {name}")
            self._status[name] = ping_server(name)

    def get_status(self) -> dict[str, dict[str, Any]]:
        """Return last-known health status for all servers."""
        return dict(self._status)

    def refresh_status(self, name: str) -> dict[str, Any]:
        """Re-ping a single server and cache the result."""
        self._status[name] = ping_server(name)
        return self._status[name]
