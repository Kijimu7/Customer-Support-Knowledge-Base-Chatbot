"""MCP server for PostgreSQL — live SQL queries, schema introspection."""
from __future__ import annotations

import asyncio
import os
import re
import sys

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent
from loguru import logger
from dotenv import load_dotenv

load_dotenv()

server = Server("postgres-server")

_DSN = os.getenv("POSTGRES_DSN", "")
_schema_cache: str = ""

# Only allow SELECT statements
_SELECT_PATTERN = re.compile(r"^\s*SELECT\b", re.IGNORECASE)


def _get_conn():
    import psycopg2
    return psycopg2.connect(_DSN)


def _load_schema() -> str:
    global _schema_cache
    if _schema_cache:
        return _schema_cache
    if not _DSN:
        return "No POSTGRES_DSN configured."
    try:
        conn = _get_conn()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT table_name, column_name, data_type
            FROM information_schema.columns
            WHERE table_schema = 'public'
            ORDER BY table_name, ordinal_position
            """
        )
        rows = cur.fetchall()
        conn.close()
        lines = []
        current_table = None
        for table, col, dtype in rows:
            if table != current_table:
                lines.append(f"\nTable: {table}")
                current_table = table
            lines.append(f"  {col} ({dtype})")
        _schema_cache = "\n".join(lines)
        return _schema_cache
    except Exception as exc:
        return f"Schema load error: {exc}"


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="execute_sql",
            description="Execute a SELECT query against PostgreSQL and return results",
            inputSchema={
                "type": "object",
                "properties": {"sql": {"type": "string", "description": "SELECT statement only"}},
                "required": ["sql"],
            },
        ),
        Tool(
            name="get_schema",
            description="Return the PostgreSQL schema (table and column names)",
            inputSchema={"type": "object", "properties": {}},
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    if name == "get_schema":
        return [TextContent(type="text", text=_load_schema())]

    if name == "execute_sql":
        sql = arguments.get("sql", "").strip()
        if not _SELECT_PATTERN.match(sql):
            return [TextContent(type="text", text="Error: Only SELECT statements are permitted.")]
        if not _DSN:
            return [TextContent(type="text", text="Error: POSTGRES_DSN not configured.")]
        try:
            conn = _get_conn()
            cur = conn.cursor()
            cur.execute(sql)
            rows = cur.fetchmany(100)
            cols = [desc[0] for desc in cur.description]
            conn.close()
            lines = [" | ".join(cols)]
            lines += [" | ".join(str(v) for v in row) for row in rows]
            return [TextContent(type="text", text="\n".join(lines))]
        except Exception as exc:
            return [TextContent(type="text", text=f"SQL error: {exc}")]

    return [TextContent(type="text", text=f"Unknown tool: {name}")]


if __name__ == "__main__":
    _load_schema()
    asyncio.run(stdio_server(server))
