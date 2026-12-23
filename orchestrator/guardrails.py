"""Runtime guardrails for LLM tool calls.

  1. Structured-output validation (JSON schema) on model-supplied arguments.
  2. One read-only rule for SQL, shared with the sql-exec server.
  3. Retry-with-backoff for lost connections. A tool that ran and failed is
     not retried, because it would fail again.
  4. Empty tool results are rejected before they re-enter the model's context.

The number check on finished answers is in grounding.py.
"""
from __future__ import annotations

from typing import Any, Callable

import jsonschema
from tenacity import (
    AsyncRetrying,
    retry,
    retry_if_not_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from mcp_servers.sql_exec.guard import check_read_only

_RETRY = dict(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=0.3, max=4), reraise=True)


class GuardrailError(Exception):
    pass


class ToolCallError(Exception):
    """The tool ran and reported a failure (`isError` in MCP)."""


def validate_json(payload: dict, schema: dict) -> dict:
    """Raise GuardrailError if payload violates schema."""
    try:
        jsonschema.validate(instance=payload, schema=schema)
    except jsonschema.ValidationError as exc:
        raise GuardrailError(f"schema validation failed: {exc.message}") from exc
    return payload


@retry(**_RETRY)
def call_with_retry(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Run a *sync* callable with exponential backoff on failure."""
    return fn(*args, **kwargs)


async def acall_with_retry(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Run an *async* callable with exponential backoff.

    Retries the awaited execution (not just coroutine creation), so transient
    transport failures are actually retried. ToolCallError is passed on at once.
    """
    async for attempt in AsyncRetrying(retry=retry_if_not_exception_type(ToolCallError), **_RETRY):
        with attempt:
            return await fn(*args, **kwargs)


def verify_tool_result(result: Any) -> Any:
    """Reject empty tool results. Failures arrive as ToolCallError, not as text."""
    if result is None or (isinstance(result, str) and not result.strip()):
        raise GuardrailError("tool returned no result")
    return result


def assert_read_only_sql(sql: str) -> str:
    """Allow exactly one SELECT statement (see mcp_servers/sql_exec/guard.py)."""
    try:
        return check_read_only(sql)
    except ValueError as exc:
        raise GuardrailError(str(exc)) from exc
