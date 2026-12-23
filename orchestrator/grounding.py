"""Find numbers in an answer that no tool result supports.

A model can copy ten numbers correctly and get the eleventh wrong. This check
looks for every number of an answer or document in the tool results and returns
the ones it cannot find, so the user knows what to verify.

It compares at the precision that is printed: "$609K" matches 609157.73 and
"34%" matches 0.342. It cannot tell whether a correct number is used in the
wrong sentence.
"""
from __future__ import annotations

import re

_NUMBER = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
_IN_TEXT = re.compile(rf"(?<![\w.])(\$?)({_NUMBER})\s?(%|[KkMm]\b)?")
_IGNORED = re.compile(r"\d{4}-\d{2}-\d{2}|/\S+")  # ISO dates and file paths
_SCALE = {"k": 1_000, "m": 1_000_000}


def _is_label(value: float, printed: str, symbols: str) -> bool:
    """Small counts ("3 campaigns") and years are not findings."""
    plain = printed.isdigit() and not symbols
    return plain and (value <= 12 or 1900 <= value <= 2100)


def unsupported_numbers(text: str, sources: list[str]) -> list[str]:
    known = [float(n.replace(",", "")) for s in sources for n in re.findall(_NUMBER, s)]
    missing: list[str] = []
    for match in _IN_TEXT.finditer(_IGNORED.sub(" ", text)):
        dollar, printed, suffix = match[1], match[2], (match[3] or "").lower()
        value = float(printed.replace(",", ""))
        if _is_label(value, printed, dollar + suffix):
            continue
        scale = _SCALE.get(suffix, 1)
        decimals = len(printed.partition(".")[2])
        tolerance = 0.5 * 10**-decimals * scale + 1e-9
        candidates = known + [k * 100 for k in known] if suffix == "%" else known
        if not any(abs(k - value * scale) <= tolerance for k in candidates):
            missing.append(match[0].strip())
    return list(dict.fromkeys(missing))
