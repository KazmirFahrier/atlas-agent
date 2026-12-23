import sys

import pytest

from mcp_servers.py_sandbox import sandbox
from mcp_servers.py_sandbox.sandbox import run_python


def test_basic_stdout():
    r = run_python("print(2 + 2)")
    assert r.ok and r.output.strip() == "4"


def test_runaway_loop_is_stopped():
    # Stopped by either the CPU rlimit (SIGXCPU) or the wall-clock timeout.
    r = run_python("while True:\n    pass")
    assert not r.ok
    assert "limit" in r.output.lower() or "timed out" in r.output.lower()


def test_error_is_reported():
    r = run_python("raise ValueError('nope')")
    assert not r.ok and "ERROR" in r.output


def test_computation_over_fetched_data():
    # The real use case: rank rows the SQL tool already returned.
    code = (
        "rows=[('A',0.8),('B',3.1),('C',0.5)]\n"
        "worst=sorted(rows,key=lambda r:r[1])[:2]\n"
        "print([r[0] for r in worst])"
    )
    r = run_python(code)
    assert r.ok and "['C', 'A']" in r.output


def test_environment_does_not_contain_secrets(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "secret")
    r = run_python("import os; print(sorted(os.environ))")
    assert r.ok and "ANTHROPIC" not in r.output


def test_long_errors_keep_their_last_line():
    r = run_python("import json\n" + "x = 1\n" * 5 + "def f(n):\n    return f(n - 1) if n else json.loads('nope')\nf(60)")
    assert not r.ok and "JSONDecodeError" in r.output


def test_a_sleeping_snippet_is_stopped(monkeypatch):
    # Sleeping uses no CPU time, so only the wall-clock limit can catch it.
    monkeypatch.setattr(sandbox, "WALL_TIMEOUT_S", 1)
    r = run_python("import time; time.sleep(15)")
    assert not r.ok and "timed out" in r.output


def test_files_cannot_be_written():
    r = run_python("f = open('x.txt', 'w'); f.write('hello'); f.flush()")
    assert not r.ok


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="the memory limit is applied on Linux only")
def test_memory_is_limited():
    r = run_python("print(len(bytearray(1024 ** 3)))")
    assert not r.ok and "MemoryError" in r.output
