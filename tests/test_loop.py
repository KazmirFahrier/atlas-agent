"""The real loop, MCP client and servers, with a scripted model in place of the API."""
import dataclasses
import os
from pathlib import Path
from types import SimpleNamespace as NS

import anthropic
import pytest

from orchestrator import agent, mcp_client
from orchestrator.memory import MemoryStore


def tool(name, **args):
    block = NS(type="tool_use", id="t1", name=name, input=args)
    return NS(stop_reason="tool_use", content=[block])


def text(words, stop="end_turn"):
    return NS(stop_reason=stop, content=[NS(type="text", text=words)])


@pytest.fixture
def run(monkeypatch):
    """Play the scripted replies. Returns the answer, the trace and every request that was sent."""
    agent.set_store(MemoryStore())
    monkeypatch.setattr(agent, "CONFIG", dataclasses.replace(agent.CONFIG, anthropic_api_key="x"))

    def go(*replies, question="q"):
        script, sent = iter(replies), []

        def create(**request):
            sent.append(list(request["messages"]))
            return next(script)

        monkeypatch.setattr(anthropic, "Anthropic", lambda **kw: NS(messages=NS(create=create)))
        answer, trace = agent.answer_traced(question, "s")
        return answer, trace, sent

    yield go
    agent.set_store(MemoryStore())


def last_result(sent):
    return sent[-1][-1]["content"][0]


def test_rows_from_the_database_reach_the_model(run):
    sql = "SELECT COUNT(*) AS n FROM campaign_daily"
    _, trace, sent = run(tool("sql__query", query=sql), text("There are 720 rows."))
    assert trace == ["sql.query"]
    assert '"n": 720' in last_result(sent)["content"]


def test_a_write_comes_back_as_an_error(run):
    _, trace, sent = run(tool("sql__query", query="DROP TABLE campaign_daily"), text("sorry"))
    assert trace == [] and last_result(sent)["is_error"]


@pytest.mark.parametrize("name", ["query", "sql__nope", "nope__query"])
def test_an_invented_tool_name_is_an_error_the_model_can_read(run, name):
    answer, trace, sent = run(tool(name), text("recovered"))
    assert answer == "recovered" and trace == []
    assert "unknown tool" in last_result(sent)["content"]


def test_the_reason_for_a_python_error_reaches_the_model(run):
    code = "def f(row):\n    return row['revenue']\n\ndef g(rows):\n    return [f(r) for r in rows]\n\nprint(g([{}]))"
    _, trace, sent = run(tool("py__run", code=code), text("ok"))
    assert trace == [] and last_result(sent)["is_error"]
    assert "KeyError: 'revenue'" in last_result(sent)["content"]


def test_output_that_starts_with_error_is_a_normal_result(run):
    _, trace, sent = run(tool("py__run", code="print('Error rate: 0.03')"), text("ok"))
    assert trace == ["py.run"] and "is_error" not in last_result(sent)


@pytest.mark.parametrize("stop", ["max_tokens", "refusal"])
def test_a_cut_off_answer_is_marked(run, stop):
    answer, _, _ = run(text("The total was", stop=stop))
    assert "Incomplete answer" in answer and stop in answer


def test_the_loop_stops_at_the_step_limit(run, monkeypatch):
    monkeypatch.setattr(agent, "CONFIG", dataclasses.replace(agent.CONFIG, max_steps=2))
    answer, trace, _ = run(*[tool("sql__schema")] * 3)
    assert "Incomplete answer" in answer and len(trace) == 2


def test_a_number_without_a_source_is_reported(run):
    sql = ("SELECT campaign, SUM(spend) AS spend, SUM(revenue) AS revenue FROM campaign_daily "
           "GROUP BY 1 ORDER BY SUM(revenue) / SUM(spend) LIMIT 2")
    brief = tool("docgen__pdf_brief", title="Brief", summary="Losses are 34% of spend.", bullets=["Cut both"])
    answer, trace, _ = run(tool("sql__query", query=sql), brief, text("Done."))
    assert trace == ["sql.query", "docgen.pdf_brief"]
    assert "Please check" in answer and "34%" in answer
    assert len(list(Path(os.environ["ATLAS_OUT_DIR"]).glob("brief-*.pdf"))) >= 1


def test_the_next_question_can_see_how_a_number_was_made(run):
    sql = "SELECT COUNT(*) AS n FROM campaign_daily"
    run(tool("sql__query", query=sql), text("There are 720 rows."))
    _, _, sent = run(text("I counted them."), question="How did you get that?")
    history = "\n".join(m["content"] for m in sent[0])
    assert sql in history and '"n": 720' in history


def test_a_dead_server_is_started_again(run, monkeypatch):
    original, killed = mcp_client.McpClient.call, []

    async def call(self, server, name, args):
        if not killed:
            killed.append(True)
            await original(self, "py", "run", {"code": "import os, signal; os.kill(os.getppid(), signal.SIGKILL)"})
        return await original(self, server, name, args)

    monkeypatch.setattr(mcp_client.McpClient, "call", call)
    _, trace, sent = run(tool("py__run", code="print(6 * 7)"), text("42"))
    assert trace == ["py.run"] and last_result(sent)["content"].strip() == "42"


def test_tool_servers_do_not_get_the_api_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "secret")
    monkeypatch.setenv("ATLAS_ROW", "1")
    env = mcp_client._server_env()
    assert "ANTHROPIC_API_KEY" not in env and env["ATLAS_ROW"] == "1" and "PATH" in env
