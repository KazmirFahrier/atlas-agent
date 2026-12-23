"""Minimal HTTP wrapper for Cloud Run.

  POST /ask           {"question": ..., "session_id": ...} -> {"answer": ...}
  GET  /files/<name>  a brief or deck that an answer refers to
  GET  /health        {"status": "ok"}

Errors come back as JSON with a status code: 400 for a bad request, 502 when the
agent cannot answer. There is no login (see docs/DEPLOY.md).
Uses only the stdlib so the container stays small.
"""
from __future__ import annotations

import json
import os
import re
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .agent import answer

MAX_BODY = 1_000_000
FILE_TYPES = {
    "pdf": "application/pdf",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}
# Only names that docgen creates. This also rules out paths such as ../.env
FILE_NAME = re.compile(r"/files/((?:brief|deck)-[0-9a-f]{16}\.(pdf|pptx))")


class BadRequest(Exception):
    pass


class Handler(BaseHTTPRequestHandler):
    def _send_bytes(self, code: int, payload: bytes, content_type: str, **headers: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)
        self.end_headers()
        self.wfile.write(payload)

    def _send(self, code: int, body: dict) -> None:
        self._send_bytes(code, json.dumps(body).encode(), "application/json")

    def do_GET(self) -> None:
        if self.path in ("/health", "/healthz"):
            self._send(200, {"status": "ok"})
            return
        match = FILE_NAME.fullmatch(self.path)
        path = Path(os.environ.get("ATLAS_OUT_DIR", "out")) / match[1] if match else None
        if path is None or not path.is_file():
            self._send(404, {"error": "not found"})
            return
        self._send_bytes(200, path.read_bytes(), FILE_TYPES[match[2]],
                         Content_Disposition=f'attachment; filename="{match[1]}"')

    def _read_question(self) -> tuple[str, str | None]:
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError:
            raise BadRequest("Content-Length is not a number") from None
        if not 0 <= length <= MAX_BODY:
            raise BadRequest(f"the body must be smaller than {MAX_BODY} bytes")
        try:
            data = json.loads(self.rfile.read(length))
        except ValueError:
            raise BadRequest("the body is not valid JSON") from None
        question = data.get("question") if isinstance(data, dict) else None
        if not isinstance(question, str) or not question.strip():
            raise BadRequest('send {"question": "..."} with some text')
        session_id = data.get("session_id")
        if session_id is not None and not isinstance(session_id, str):
            raise BadRequest("session_id must be text")
        return question, session_id

    def do_POST(self) -> None:
        if self.path != "/ask":
            self._send(404, {"error": "not found"})
            return
        try:
            question, session_id = self._read_question()
        except BadRequest as exc:
            self._send(400, {"error": str(exc)})
            return
        try:
            result = answer(question, session_id)
        except Exception:  # details go to the log, not to the caller
            traceback.print_exc(file=sys.stderr)
            self._send(502, {"error": "Atlas could not answer. The server log has the details."})
            return
        self._send(200, {"answer": result})


def main() -> None:
    port = int(os.environ.get("PORT", "8080"))
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
