from orchestrator.memory import MemoryStore, SqliteMemoryStore


def _tokens(messages):
    return sum(len(m["content"]) // 4 for m in messages)


def test_assemble_never_exceeds_the_budget():
    s = MemoryStore().get("s1")
    for i in range(8):
        s.add("user", f"question {i}")
        s.add("tool", str(i) * 8000, pinned=True)  # ~2,000 tokens each
        s.add("assistant", f"answer {i}")
    s.add("user", "and now?")
    messages = s.assemble(token_budget=8000)
    contents = [m["content"] for m in messages]
    assert _tokens(messages) <= 8000
    assert "7" * 8000 in contents and "0" * 8000 not in contents  # new evidence stays, old goes
    assert contents[-1] == "and now?"


def test_a_large_result_does_not_push_out_the_conversation():
    s = MemoryStore().get("s2")
    s.add("user", "first question")
    s.add("tool", "b" * 200, pinned=True)  # 50 tokens: inside its share, but does not fit any more
    s.add("assistant", "c" * 240)          # 60 tokens
    s.add("tool", "d" * 4000, pinned=True)  # 1,000 tokens: larger than the whole budget
    s.add("user", "now")
    assert [m["content"] for m in s.assemble(token_budget=100)] == ["first question", "c" * 240, "now"]


def test_the_current_question_is_kept_even_if_it_is_long():
    s = MemoryStore().get("s4")
    s.add("user", "x" * 40_000)
    assert len(s.assemble(token_budget=8000)) == 1


def test_messages_start_with_a_user_turn():
    s = MemoryStore().get("s5")
    s.add("user", "x" * 4000)
    s.add("assistant", "short answer")
    s.add("user", "next")
    assert [m["role"] for m in s.assemble(token_budget=100)] == ["user"]


def test_tool_role_mapped_to_user():
    s = MemoryStore().get("s6")
    s.add("tool", "result", pinned=True)
    assert s.assemble(1000)[0]["role"] == "user"


def test_sqlite_persists_across_instances(tmp_path):
    db = str(tmp_path / "sessions.db")
    store = SqliteMemoryStore(db)
    sess = store.get("abc")
    sess.add("user", "hello")
    sess.add("assistant", "hi", pinned=True)

    reopened = SqliteMemoryStore(db).get("abc")
    assert [t.content for t in reopened.turns] == ["hello", "hi"]
    assert reopened.turns[1].pinned is True
