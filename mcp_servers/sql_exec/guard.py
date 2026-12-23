"""The one read-only rule for SQL, shared by the agent and the sql-exec server.

DuckDB's own parser decides what the text is. A list of forbidden words cannot:
it blocks a harmless column called `created_at` and misses `EXPORT DATABASE`.
"""
from __future__ import annotations

import duckdb


def check_read_only(sql: str) -> str:
    """Return the query unchanged, or raise ValueError if it is not one SELECT."""
    try:
        statements = duckdb.extract_statements(sql)
    except duckdb.Error as exc:
        raise ValueError(str(exc)) from exc
    if len(statements) != 1 or statements[0].type != duckdb.StatementType.SELECT:
        raise ValueError("send exactly one SELECT (or WITH ... SELECT) statement")
    return sql
