import json

import duckdb
import pytest
from mcp.server.fastmcp.exceptions import ToolError

from mcp_servers.sql_exec import server as sql


def test_result_says_when_rows_were_cut():
    out = json.loads(sql.query("SELECT * FROM campaign_daily"))
    assert len(out["rows"]) == sql.ROW_CAP and out["truncated"] is True
    out = json.loads(sql.query("SELECT campaign, SUM(spend) AS spend FROM campaign_daily GROUP BY 1"))
    assert len(out["rows"]) == 6 and out["truncated"] is False


@pytest.mark.parametrize("call", ["read_text('{}')", "read_csv('{}')", "'{}'"])
def test_a_select_cannot_read_other_files(tmp_path, call):
    secret = tmp_path / "secret.csv"
    secret.write_text("a\nnot for the model\n")
    with pytest.raises(ToolError, match="(?i)disabled|permission|does not exist"):
        sql.query(f"SELECT * FROM {call.format(secret)}")


def test_a_second_statement_is_refused(tmp_path):
    with pytest.raises(ToolError, match="exactly one SELECT"):
        sql.query(f"SELECT 1; EXPORT DATABASE '{tmp_path / 'export'}'")
    assert not (tmp_path / "export").exists()


def test_the_connection_itself_refuses_writes():
    con = sql._connect()  # what remains if the check on the statement is ever wrong
    with pytest.raises(duckdb.Error, match="read-only"):
        con.execute("DELETE FROM campaign_daily")
    con.close()


def test_a_slow_query_is_stopped():
    slow = "SELECT COUNT(*) FROM range(1000000) a, range(1000000) b WHERE hash(a.range + b.range) % 7 = 0"
    with pytest.raises(ToolError, match="stopped after 1 seconds"):
        sql.query(slow)


def test_the_error_names_the_wrong_column():
    with pytest.raises(ToolError, match="revenu"):
        sql.query("SELECT revenu FROM campaign_daily")
