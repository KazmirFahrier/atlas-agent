import pytest

from orchestrator.grounding import unsupported_numbers

ROWS = ['{"rows": [{"campaign": "A", "spend": 110630.16, "revenue": 86505.15, "share": 0.342}], "truncated": false}']


@pytest.mark.parametrize("text", [
    "Spend was $110,630.16.", "Spend was about $111K.", "Revenue: $86.5k", "Campaign A took 34.2% of spend, or 34%.",
    "The 3 worst campaigns of 2026, see /srv/out/brief-1234567890123456.pdf", "From 2026-04-14 to 2026-07-13", "Q4",
])
def test_supported_numbers_and_labels_pass(text):
    assert unsupported_numbers(text, ROWS) == []


@pytest.mark.parametrize("text, expected", [
    ("Losses are 35% of spend", ["35%"]), ("Shift $80K to B", ["$80K"]), ("Spend was $110,630.99", ["$110,630.99"]),
    ("Expect 40% more, yes 40%", ["40%"]), ("ROAS floor of 2.0", ["2.0"]),
])
def test_numbers_without_a_source_are_listed(text, expected):
    assert unsupported_numbers(text, ROWS) == expected
