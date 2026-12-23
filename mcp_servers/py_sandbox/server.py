"""py-sandbox MCP server: run short Python analysis snippets under limits.

Isolation logic lives in `sandbox.run_python` (importable + unit-tested):
CPU/memory/file-size rlimits, throwaway cwd, wall-clock timeout, stdout cap.

The limits do not block the network or hide the user's files. See sandbox.py
for what is needed before running code from people you do not trust.
"""
from __future__ import annotations

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from .sandbox import run_python

mcp = FastMCP("py-sandbox")


@mcp.tool()
def run(code: str) -> str:
    """Execute a short Python snippet and return its stdout.

    Use it for every calculation on data you already fetched via SQL: shares,
    differences, rankings. Standard library only. Each run starts empty, so paste the
    data into the code and print what you want back. Limits: 4 CPU-seconds, 8 seconds
    in total and 256 MB. Files cannot be written. Do not use the network.
    """
    result = run_python(code)
    if not result.ok:
        raise ToolError(result.output)  # sets isError, so the agent knows it failed
    return result.output


if __name__ == "__main__":
    mcp.run()
