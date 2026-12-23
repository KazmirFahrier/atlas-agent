import asyncio
import base64
import re
import zlib
from pathlib import Path

import pytest
from mcp.server.fastmcp.exceptions import ToolError
from pptx import Presentation

from mcp_servers.docgen import server as docs


def call(tool, **args):
    """Go through MCP's own argument checks, as a real call does."""
    content = asyncio.run(docs.mcp.call_tool(tool, args))
    blocks = content[0] if isinstance(content, tuple) else content
    return blocks[0].text


def pdf(path):
    """Page count and text, with no extra package."""
    data, text = Path(path).read_bytes(), ""
    for stream in re.findall(rb"stream\r?\n(.*?)\r?\n?endstream", data, re.S):
        page = zlib.decompress(base64.a85decode(stream.strip().removesuffix(b"~>"))).decode("latin-1")
        text += "".join(re.findall(r"\((.*?)\) Tj", page))
    return len(re.findall(rb"/Type\s*/Page\b", data)), text


def test_markup_characters_are_printed_as_text():
    _, text = pdf(call("pdf_brief", title="A & B", summary="spend<budget and x>y", bullets=["<b>ROAS</b> < 1"]))
    assert "spend<budget and x>y" in text and "<b>ROAS</b> < 1" in text


def test_the_longest_allowed_brief_fits_on_one_page():
    words = "WIDE Words and more " * 30  # wider than normal text
    pages, _ = pdf(call("pdf_brief", title=words[:80], summary=words[:600], bullets=[words[:160]] * 6))
    assert pages == 1


@pytest.mark.parametrize("bullets", [[], ["point"] * 7, ["x" * 161]])
def test_bullets_outside_the_limits_are_refused(bullets):
    with pytest.raises(ToolError):
        call("pdf_brief", title="T", summary="S", bullets=bullets)


def test_reports_do_not_overwrite_each_other():
    args = {"title": "T", "summary": "S", "bullets": ["point"]}
    assert call("pdf_brief", **args) != call("pdf_brief", **args)


def test_a_deck_has_a_title_slide_and_the_content():
    path = call("slide_deck", title="Deck", slides=[{"heading": "One", "bullets": ["a", "b"]}])
    slides = Presentation(path).slides
    assert [s.shapes.title.text for s in slides] == ["Deck", "One"]
    assert slides[1].placeholders[1].text_frame.text == "a\nb"


@pytest.mark.parametrize("slide", [
    {"title": "wrong field", "bullets": ["a"]}, {"heading": "One", "bullets": "hello"}, {"heading": "One"},
])
def test_a_malformed_slide_is_refused(slide):
    with pytest.raises(ToolError):
        call("slide_deck", title="Deck", slides=[slide])
