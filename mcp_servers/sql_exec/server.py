"""sql-exec MCP server: read-only queries against the DuckDB warehouse.

Protection, in order of importance:
  1. the database file is opened read-only;
  2. DuckDB may not touch any other file or the network;
  3. only a single SELECT statement is accepted (see guard.py);
  4. a query is stopped after a time limit, and the result is cut at a row cap.

Tools: `query` and `schema`. Run standalone:  python -m mcp_servers.sql_exec.server
"""
from __future__ import annotations

import json
import os
import threading

import duckdb
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from .guard import check_read_only

DB_PATH = os.environ.get("ATLAS_DB_PATH", "data/warehouse.duckdb")
TIMEOUT_S = float(os.environ.get("ATLAS_SQL_TIMEOUT_S", "10"))
ROW_CAP = 500

mcp = FastMCP("sql-exec")


def _connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(DB_PATH, read_only=True)
    # read_only protects the warehouse file only. These two settings stop a SELECT
    # from reading other files (read_text, read_csv) and from undoing the setting.
    con.execute("SET enable_external_access = false")
    con.execute("SET lock_configuration = true")
    return con


@mcp.tool()
def query(query: str) -> str:
    """Run one read-only SQL SELECT against the marketing warehouse (table: campaign_daily).

    Columns: day, campaign, channel, spend, impressions, clicks, conversions, revenue.
    Returns JSON: {"rows": [...], "truncated": bool}. At most 500 rows come back. If
    "truncated" is true, rows are missing, so do not add them up: aggregate in SQL instead.
    """
    try:
        check_read_only(query)
    except ValueError as exc:
        raise ToolError(str(exc)) from exc
    con = _connect()
    timer = threading.Timer(TIMEOUT_S, con.interrupt)
    timer.start()
    try:
        cur = con.execute(query)
        cols = [d[0] for d in cur.description]
        rows = cur.fetchmany(ROW_CAP + 1)  # one extra row tells us that rows were cut
    except duckdb.InterruptException as exc:
        raise ToolError(f"query stopped after {TIMEOUT_S:g} seconds; make it smaller") from exc
    except duckdb.Error as exc:
        raise ToolError(str(exc)) from exc
    finally:
        timer.cancel()
        con.close()
    result = {
        "rows": [dict(zip(cols, r)) for r in rows[:ROW_CAP]],
        "truncated": len(rows) > ROW_CAP,
    }
    return json.dumps(result, default=str)


@mcp.tool()
def schema() -> str:
    """Return the warehouse schema so the model can write correct SQL."""
    con = _connect()
    try:
        rows = con.execute("DESCRIBE campaign_daily").fetchall()
        return json.dumps([{"column": r[0], "type": r[1]} for r in rows])
    finally:
        con.close()


if __name__ == "__main__":
    mcp.run()
