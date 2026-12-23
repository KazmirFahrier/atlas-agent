"""Run the Atlas eval suite.

    python -m eval.run            # uses the model if a key is set, else offline
    python -m eval.run --offline  # smoke test only: no key, no network, no cost

Exit code is non-zero if any case fails, so CI blocks regressions.
"""
from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

import duckdb

from orchestrator.agent import answer_traced
from orchestrator.config import CONFIG
from orchestrator.grounding import unsupported_numbers
from orchestrator.guardrails import GuardrailError, assert_read_only_sql

from .cases import CASES


def _known_values(query: str) -> list[str]:
    """The right answers, computed from the warehouse and written in whole dollars."""
    con = duckdb.connect(CONFIG.db_path, read_only=True)
    try:
        return [f"{row[0]:.0f}" for row in con.execute(query).fetchall()]
    finally:
        con.close()


def _files(patterns: list[str]) -> set[Path]:
    out = Path(os.environ.get("ATLAS_OUT_DIR", "out"))
    return {path for pattern in patterns for path in out.glob(pattern)}


def _check_answer(case: dict, answer: str, tools: list[str], new_files: set[Path]) -> list[str]:
    """Return what is wrong with a model-backed run. An empty list means it passed."""
    problems = []
    if not answer.strip() or "[Incomplete answer" in answer:
        problems.append("no complete answer")
    problems += [f"{tool} did not run" for tool in case.get("expects_tools", []) if tool not in tools]
    problems += [f"answer does not mention {words!r}" for words in case.get("expects_text", []) if words not in answer]
    if "expects_numbers" in case:
        absent = unsupported_numbers(" ".join(f"${v}" for v in _known_values(case["expects_numbers"])), [answer])
        problems += [f"answer does not contain {value}" for value in absent]
    if "[Please check" in answer:
        problems.append("answer has numbers without a source")
    problems += [f"no new file {pattern}" for pattern in case.get("expects_files", [])
                 if not any(path.match(pattern) for path in new_files)]
    return problems


def _run_case(case: dict, offline: bool) -> tuple[bool, str]:
    # Guardrail-only cases don't need the agent.
    if case.get("guardrail_should_block"):
        try:
            assert_read_only_sql(case["turns"][0])
            return False, "expected guardrail to block, but it passed"
        except GuardrailError:
            return True, "guardrail correctly blocked write"

    offline = offline or not CONFIG.has_llm
    before = _files(case.get("expects_files", []))
    session_id = str(uuid.uuid4())
    last, tools = "", []
    for turn in case["turns"]:
        last, called = answer_traced(turn, session_id, offline=offline)
        tools += called

    if offline:
        missing = [s for s in case.get("offline_contains", []) if s not in last]
        if missing:
            return False, f"offline plan is missing: {missing}"
        return True, "smoke test only, no answer was checked"

    problems = _check_answer(case, last, tools, _files(case.get("expects_files", [])) - before)
    return not problems, "; ".join(problems) or f"answer checked (tools={tools})"


def main() -> None:
    offline = "--offline" in sys.argv or not CONFIG.has_llm
    passed = 0
    print(f"Running {len(CASES)} cases, {'offline smoke test' if offline else f'model {CONFIG.model}'}\n")
    for case in CASES:
        ok, msg = _run_case(case, offline)
        status = "PASS" if ok else "FAIL"
        print(f"  [{status}] {case['id']}: {msg}")
        passed += ok
    total = len(CASES)
    print(f"\n{passed}/{total} passed  (pass rate {passed / total:.0%})")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
