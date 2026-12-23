"""Thin MCP client wrapper.

Connects to the local MCP servers over stdio, lists their tools, and exposes
a uniform `call(tool_name, args)` used by the agent loop. Keeping this behind
one interface means the agent doesn't care whether a tool is the Python
sql-exec server or the TypeScript greeter server.

The server registry is static below; all servers run locally over stdio.
"""
from __future__ import annotations

import os
import sys
from contextlib import AsyncExitStack
from datetime import timedelta
from typing import Any

from .guardrails import ToolCallError

# The `mcp` package provides the client session + stdio transport.
try:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import get_default_environment, stdio_client

    _HAS_MCP = True
except Exception:  # allow import without the dependency installed (offline eval)
    _HAS_MCP = False


SERVERS: dict[str, list[str]] = {
    "sql": [sys.executable, "-m", "mcp_servers.sql_exec.server"],
    "py": [sys.executable, "-m", "mcp_servers.py_sandbox.server"],
    "docgen": [sys.executable, "-m", "mcp_servers.docgen.server"],
    # TypeScript server (build first: cd mcp_servers_ts && npm ci && npm run build)
    "greeter": ["node", "mcp_servers_ts/dist/server.js"],
}


CALL_TIMEOUT = timedelta(seconds=60)


def _server_env() -> dict[str, str]:
    """What a tool server gets to see: basics and ATLAS_* settings, never the API key."""
    settings = {k: v for k, v in os.environ.items() if k.startswith("ATLAS_") or k == "PYTHONPATH"}
    return {**get_default_environment(), **settings}


class McpClient:
    def __init__(self) -> None:
        self._stack = AsyncExitStack()
        self._sessions: dict[str, "ClientSession"] = {}

    async def connect(self, names: list[str]) -> None:
        if not _HAS_MCP:
            raise RuntimeError("mcp package not installed")
        for name in names:
            await self._open(name)

    async def _open(self, name: str) -> None:
        cmd, *args = SERVERS[name]
        params = StdioServerParameters(command=cmd, args=args, env=_server_env())
        read, write = await self._stack.enter_async_context(stdio_client(params))
        session = await self._stack.enter_async_context(ClientSession(read, write))
        await session.initialize()
        self._sessions[name] = session

    async def list_tools(self) -> list[dict[str, Any]]:
        tools: list[dict[str, Any]] = []
        for name, session in self._sessions.items():
            resp = await session.list_tools()
            for tool in resp.tools:
                tools.append(
                    {
                        "server": name,
                        "name": tool.name,
                        "description": tool.description,
                        "input_schema": tool.inputSchema,
                    }
                )
        return tools

    async def call(self, server: str, tool: str, args: dict[str, Any]) -> Any:
        try:
            result = await self._sessions[server].call_tool(tool, args, read_timeout_seconds=CALL_TIMEOUT)
        except Exception:  # the server died or hangs: start a new one, so that a retry can work
            await self._open(server)
            raise
        # MCP returns content parts; join text parts for the agent.
        text = "".join(part.text for part in result.content if getattr(part, "type", "") == "text")
        if result.isError:
            raise ToolCallError(text or "the tool failed without a message")
        return text

    async def close(self) -> None:
        await self._stack.aclose()
