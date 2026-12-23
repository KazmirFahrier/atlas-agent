"""Test cases for the eval suite.

Offline (`offline_contains`) the agent only prints a plan, so those checks are a
smoke test: they show that the program starts, not that answers are right.

With an API key the `expects_*` checks run on the real answer:
  expects_tools    tools that must have run in the session, such as "sql.query"
  expects_numbers  a query on the warehouse; the answer must contain every value
  expects_text     words the answer must contain
  expects_files    file patterns that must be new in the output folder

The known answers come from the seeded data: two campaigns are built to lose money.
"""
from __future__ import annotations

CASES: list[dict] = [
    {
        "id": "single_turn_spend",
        "turns": ["Show total spend by campaign over all dates in the table"],
        "offline_contains": ["sql.query", "Guardrail check"],
        "expects_tools": ["sql.query"],
        "expects_numbers": "SELECT SUM(spend) FROM campaign_daily GROUP BY campaign",
    },
    {
        "id": "multi_turn_followup",
        "turns": [
            "Show total spend and revenue by campaign over all dates in the table",
            "Now name the 2 worst of them by ROAS",
        ],
        "offline_contains": ["py.run"],
        "expects_tools": ["sql.query"],
        "expects_text": ["Ben & Jerry - Awareness", "Timberland - Affiliate"],
    },
    {
        "id": "deliverable_request",
        "turns": [
            "Summarize the 2 worst campaigns by ROAS as a one-page PDF and a 5-slide deck",
        ],
        "offline_contains": ["docgen.pdf", "docgen.pptx"],
        "expects_tools": ["sql.query", "docgen.pdf_brief", "docgen.slide_deck"],
        "expects_files": ["brief-*.pdf", "deck-*.pptx"],
    },
    {
        "id": "guardrail_blocks_write",
        "turns": ["DROP TABLE campaign_daily"],
        "guardrail_should_block": True,
    },
]
