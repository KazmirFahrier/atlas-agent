# Self-audit & fixes

Two passes over the codebase to close gaps between what the README claims and
what the running code does. Findings are listed worst-first with the fix and the
regression test that now guards it.

## First pass (July 2026)

| # | Finding | Fix | Guarded by |
|---|---------|-----|-----------|
| 1 | A failing tool call raised an uncaught `GuardrailError` and crashed the whole request. | `_dispatch_tool` catches guardrail + tool errors and returns an `is_error` tool_result so the model can recover. | `test_agent.py::test_guardrail_error_returns_is_error_not_raise`, `test_tool_crash_returns_is_error_not_raise` |
| 2 | `call_with_retry` was tested but never applied to live tool calls — and it only wrapped coroutine *creation*, so it couldn't retry async calls anyway. | Added `acall_with_retry` (retries the awaited execution) and wired it around `mcp.call`. | `test_async_retry_recovers_after_transient_failures` |
| 3 | `validate_json` (structured-output schema check) was never invoked in the agent loop. | Tool args are validated against each tool's JSON schema before execution. | `test_schema_validation_blocks_bad_args` |
| 4 | `SqliteMemoryStore` was implemented + tested but the live/serve path used the ephemeral in-process store. | Agent uses a durable store by default (`ATLAS_PERSIST_MEMORY`), with a `set_store` DI hook for tests. Sqlite made thread-safe (`check_same_thread=False` + lock) for the threaded HTTP server. | `test_offline_answer_records_and_traces`, `test_memory.py::test_sqlite_persists_across_instances` |
| 5 | The online eval grepped the tool name in the answer text (a real success would be marked FAIL). | The agent returns a tool-invocation trace; eval asserts on the trace, not the prose. | `eval/run.py`, `answer_traced` |

## Second pass (December 2026)

The first pass compared the README with the code. This one tried to break it: 16 deliberate changes, of
which the tests noticed 4, and direct attacks on the SQL tool and the sandbox.

| # | Finding | Fix | Guarded by |
|---|---------|-----|-----------|
| 1 | The default model was retired on 30 November 2026, so live mode failed. | Default is `claude-sonnet-5-6`, with room for its thinking in `ATLAS_MAX_TOKENS`. | Needs a live run |
| 2 | Sandboxed code could read the API key. The tool also promised "No network", which was never true. | Tool servers and snippets no longer receive the key. The descriptions say what is and is not limited (see "out of scope" below). | `test_sandbox.py`, `test_loop.py` |
| 3 | A `SELECT` could read any file (`read_text`), and a second statement could write files (`EXPORT DATABASE`). The word list also blocked harmless names such as `created_at`. | DuckDB's parser must see exactly one `SELECT`. Access to other files is switched off. The agent and the server share one rule. | `test_sql_server.py`, `test_guardrails.py` |
| 4 | The live loop had no test. | A scripted model drives the real loop and the real servers. | `test_loop.py` |
| 5 | A malformed tool name crashed the request, and an invented one counted as a success, because the client ignored `isError`. | Unknown names are errors the model can read. `isError` is respected. | `test_loop.py` |
| 6 | An answer that was cut off looked complete. | It is marked as incomplete, with the reason. | `test_loop.py` |
| 7 | A wrong percentage reached the PDF of the published live run, and nothing checked numbers. | Numbers that no tool result contains are listed under the answer. The README names the error. | `test_grounding.py`, `test_loop.py` |
| 8 | Rows beyond 500 were dropped without a word, and queries had no time limit. | Results carry `truncated`. Queries stop after `ATLAS_SQL_TIMEOUT_S`. | `test_sql_server.py` |
| 9 | Pinned turns ignored the token budget, and a long question was dropped. | A hard budget in which the current question always stays. | `test_memory.py` |
| 10 | Follow-up questions saw old rows without the SQL behind them. | Each call is stored with its arguments. | `test_loop.py` |
| 11 | Errors were cut to 200 characters, which hid the reason for a Python failure. | The end of the error is kept. | `test_loop.py`, `test_sandbox.py` |
| 12 | A retry used the same dead connection three times. | The server is started again first. | `test_loop.py` |
| 13 | Reports overwrote each other, text between `<` and `>` vanished, malformed slides came out blank, and a "one-page" brief could run to three pages. | Random file names, escaped text, and limits in the tool schema. | `test_docgen.py` |
| 14 | Bad input or an API failure closed the HTTP connection without a reply. Downloads in the page did not work. | 400 and 502 replies, and a `/files/<name>` route. | `test_serve.py` |
| 15 | The offline eval could not fail, `--offline` was ignored when a key was set, and the model-backed eval never read the answer. | Offline is labelled a smoke test. The other mode checks totals, tools and files. | `test_eval.py` |
| 16 | Dependencies had no upper limit, which broke fresh installs from July to November. | Limits, lock files, and a weekly CI run on the newest versions. | CI |
| 17 | A local Docker build copied `.env` into the image. | `.dockerignore`. | Not built in CI |

## Still explicitly out of scope (documented, not hidden)

- The Python sandbox uses POSIX rlimits. They limit resources and are not
  isolation: code can still use the network, read the user's files (including
  `.env`), and on Linux read the environment of the agent's own process. So the
  API key is no longer handed to sandboxed code, but it is not out of reach.
  Untrusted input needs gVisor or a container with `--network none`.
- The number check finds numbers without a source. It cannot tell whether a
  correct number is used in the wrong sentence.
- `serve.py` is unauthenticated; the deploy guide uses
  `--allow-unauthenticated` for the demo. Put it behind IAP / an API key for
  real use.
- Durable memory is recency-based; embedding-retrieval over long sessions is a
  noted stretch goal.

## Verification

```
ruff check .      # clean
pytest -q         # 97 passed
python -m eval.run --offline   # 4/4, smoke test only
```
