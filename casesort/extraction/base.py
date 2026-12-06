"""Shared candidate type and the checks every extractor's output must pass.

An extractor only proposes. Before anything is stored, each candidate must:
  1. use a known field name,
  2. quote a source snippet that really appears in the document (grounding),
  3. for dates, parse to a real date and time,
  4. contain no prohibited legal-advice or valuation language.
Anything that fails is dropped and the reason is returned for the audit log.
"""

import re
from dataclasses import dataclass

from dateutil import parser as dateparser

from ..db import DATE_FIELDS, FACT_FIELDS
from ..guardrails import find_prohibited


@dataclass
class Candidate:
    field: str
    value: str
    source_snippet: str


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip().lower()


def parse_date(value: str):
    """Parse a date/time string. Returns a datetime or None."""
    try:
        return dateparser.parse(value, fuzzy=False)
    except (ValueError, OverflowError, TypeError):
        return None


def check_candidates(candidates, document_text):
    """Split candidates into (accepted, rejected_with_reason)."""
    accepted, rejected = [], []
    doc = _normalize(document_text)
    for c in candidates:
        if c.field not in DATE_FIELDS + FACT_FIELDS:
            rejected.append((c, "unknown field"))
        elif not c.source_snippet or _normalize(c.source_snippet) not in doc:
            rejected.append((c, "source snippet not found in document"))
        elif find_prohibited(c.value):
            rejected.append((c, "prohibited language"))
        elif c.field in DATE_FIELDS and parse_date(c.value) is None:
            rejected.append((c, "date could not be parsed"))
        else:
            if c.field in DATE_FIELDS:
                c.value = parse_date(c.value).isoformat(timespec="minutes")
            else:
                c.value = c.value.strip()
            accepted.append(c)
    return accepted, rejected
