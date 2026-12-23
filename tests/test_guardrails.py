from orchestrator.guardrails import (
    GuardrailError,
    assert_read_only_sql,
    call_with_retry,
    validate_json,
    verify_tool_result,
)

import pytest

SCHEMA = {"type": "object", "required": ["campaign"], "properties": {"campaign": {"type": "string"}}}


def test_valid_json_passes():
    assert validate_json({"campaign": "x"}, SCHEMA)["campaign"] == "x"


def test_invalid_json_raises():
    with pytest.raises(GuardrailError):
        validate_json({"campaign": 1}, SCHEMA)


def test_read_only_sql_allows_select():
    assert_read_only_sql("SELECT * FROM campaign_daily")
    assert_read_only_sql("WITH t AS (SELECT 1) SELECT * FROM t")


def test_read_only_sql_allows_harmless_words():
    assert_read_only_sql("SELECT day AS created_at FROM campaign_daily WHERE campaign LIKE '%Copy%'")
    assert_read_only_sql("-- spend by day\nSELECT day, SUM(spend) FROM campaign_daily GROUP BY 1")


@pytest.mark.parametrize("bad", [
    "DROP TABLE campaign_daily", "delete from campaign_daily", "UPDATE x SET y=1",
    "SELECT 1; EXPORT DATABASE 'somewhere'", "COPY (SELECT 1) TO 'file.csv'", "SET x = 1", "SELEC 1", "",
])
def test_read_only_sql_blocks_writes(bad):
    with pytest.raises(GuardrailError):
        assert_read_only_sql(bad)


def test_verify_rejects_empty_results_only():
    for empty in (None, "", "  \n"):
        with pytest.raises(GuardrailError):
            verify_tool_result(empty)
    assert verify_tool_result("Error rate: 0.03") == "Error rate: 0.03"


def test_retry_eventually_succeeds():
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] < 2:
            raise RuntimeError("transient")
        return "done"

    assert call_with_retry(flaky) == "done"
    assert calls["n"] == 2
