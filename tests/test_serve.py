import http.client
import json
import os
import threading
from pathlib import Path

import pytest

from orchestrator import serve


@pytest.fixture
def request_(monkeypatch):
    monkeypatch.setattr(serve.Handler, "log_message", lambda *a: None)
    web = serve.ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler)
    threading.Thread(target=web.serve_forever, daemon=True).start()

    def go(method, path, body=None):
        con = http.client.HTTPConnection("127.0.0.1", web.server_port, timeout=10)
        con.request(method, path, body=body)
        reply = con.getresponse()
        return reply.status, reply.read(), reply.headers

    yield go
    web.shutdown()
    web.server_close()


def test_an_answer(request_, monkeypatch):
    monkeypatch.setattr(serve, "answer", lambda q, s: f"{q}/{s}")
    status, body, _ = request_("POST", "/ask", json.dumps({"question": "hi", "session_id": "a"}))
    assert (status, json.loads(body)) == (200, {"answer": "hi/a"})


@pytest.mark.parametrize("body", [
    "not json", "[]", "{}", '{"question": "  "}', '{"question": 5}', '{"question": "q", "session_id": 5}', None,
])
def test_a_bad_request_gets_a_400(request_, body):
    status, reply, _ = request_("POST", "/ask", body)
    assert status == 400 and json.loads(reply)["error"]


def test_a_failure_gets_a_502_without_details(request_, monkeypatch):
    def fail(*_):
        raise RuntimeError("key sk-123 is wrong")

    monkeypatch.setattr(serve, "answer", fail)
    status, body, _ = request_("POST", "/ask", '{"question": "q"}')
    assert status == 502 and b"sk-123" not in body


def test_generated_files_can_be_downloaded_and_nothing_else(request_):
    out = Path(os.environ["ATLAS_OUT_DIR"])
    out.mkdir(exist_ok=True)
    name = "brief-0123456789abcdef.pdf"
    (out / name).write_bytes(b"%PDF")
    (out / "notes.txt").write_text("private")
    status, body, headers = request_("GET", f"/files/{name}")
    assert (status, body, headers["Content-Type"]) == (200, b"%PDF", "application/pdf")
    for path in ("/files/notes.txt", "/files/../warehouse.duckdb", "/files/brief-ffffffffffffffff.pdf", "/files/"):
        assert request_("GET", path)[0] == 404


def test_health(request_):
    assert request_("GET", "/health")[0] == 200
