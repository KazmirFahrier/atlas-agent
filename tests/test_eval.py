"""The model-backed eval must be able to fail, so check it with made-up answers."""
from types import SimpleNamespace as NS

import pytest

from eval import run
from eval.cases import CASES

SPEND, FOLLOW_UP, FILES, _ = CASES


@pytest.fixture
def score(monkeypatch):
    def go(case, answer, tools):
        monkeypatch.setattr(run, "CONFIG", NS(has_llm=True, db_path=run.os.environ["ATLAS_DB_PATH"]))
        monkeypatch.setattr(run, "answer_traced", lambda *a, **kw: (answer, tools))
        return run._run_case(case, offline=False)
    return go


def test_right_totals_pass_and_a_wrong_total_fails(score, monkeypatch):
    monkeypatch.setattr(run, "CONFIG", NS(db_path=run.os.environ["ATLAS_DB_PATH"]))
    values = run._known_values(SPEND["expects_numbers"])
    right = ", ".join(f"${int(v):,}" for v in values)
    assert len(values) == 6
    assert score(SPEND, right, ["sql.query"])[0]
    ok, why = score(SPEND, right.replace(f"${int(values[0]):,}", "$1"), ["sql.query"])
    assert not ok and values[0] in why


def test_an_empty_answer_or_a_missing_tool_fails(score):
    assert not score(FOLLOW_UP, "", ["sql.query"])[0]
    names = "Ben & Jerry - Awareness and Timberland - Affiliate"
    assert score(FOLLOW_UP, names, ["sql.query"])[0]
    assert not score(FOLLOW_UP, names, [])[0]


def test_a_missing_deck_fails(score):
    ok, why = score(FILES, "Done", ["sql.query", "docgen.pdf_brief"])
    assert not ok and "docgen.slide_deck did not run" in why and "deck-*.pptx" in why


def test_offline_flag_wins_over_a_key(monkeypatch):
    seen = []
    monkeypatch.setattr(run, "CONFIG", NS(has_llm=True))
    monkeypatch.setattr(run, "answer_traced", lambda *a, offline: (seen.append(offline), ("sql.query Guardrail check", []))[1])
    assert run._run_case(SPEND, offline=True)[0] and seen == [True]
