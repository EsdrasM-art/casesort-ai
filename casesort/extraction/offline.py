"""Rule-based extractor. Default mode: no API key and no network needed.

It reads labeled fields ("Client Name: ...", "Patient: ..."), finds the names
of the individuals a document is about, and looks for dates on lines that
mention an appointment, a hearing or a deadline. It is predictable, which is
why the tests use it, but it only understands phrasing it has rules for.
"""

import re

from .base import Candidate

FACT_RULES = {
    "client_name": re.compile(r"^\s*(?:client|client name|claimant)\s*:\s*(.+?)\s*$", re.I | re.M),
    "matter_number": re.compile(r"\b(?:matter|case|file)\s*(?:no\.?|number|#)\s*:?\s*(\d{4}-[A-Z]{2}-\d{3,5})\b", re.I),
    "matter_type": re.compile(r"^\s*matter type\s*:\s*(.+?)\s*$", re.I | re.M),
}

# Names of the individuals a document is about. The label is matched in any
# case, but the name itself must be capitalized words ("Maria Lopez").
NAME = r"([A-Z][A-Za-z.'\-]+(?:[ ][A-Z][A-Za-z.'\-]+){1,3})"
PERSON_RULES = [
    re.compile(r"^\s*(?i:patient(?: name)?|plaintiff|defendant|insured|injured party|witness)\s*:\s*"
               + NAME + r"\s*$", re.M),
    re.compile(r"\b(?i:claim of)\s+" + NAME),
]

# Which words on a line tell us what kind of date it is. Order matters:
# a line about a "hearing deadline" is a deadline, not a hearing.
DATE_KEYWORDS = [
    ("filing_deadline", re.compile(r"\b(deadline|due (?:by|on|no later)|respond by|response (?:is )?due|must be filed|file by|no later than)\b", re.I)),
    ("hearing_date", re.compile(r"\b(hearing|mediation)\b", re.I)),
    ("next_appointment", re.compile(r"\b(appointment|follow-up visit|consultation|exam is scheduled)\b", re.I)),
]

MONTHS = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?"
TIME = r"(?:\s*(?:at|@)?\s*\d{1,2}(?::\d{2})?\s*(?:[ap]\.?m\.?))?"
DATE_PATTERNS = [
    re.compile(rf"\b{MONTHS}\s+\d{{1,2}},?\s+\d{{4}}{TIME}", re.I),
    re.compile(rf"\b\d{{1,2}}/\d{{1,2}}/\d{{4}}{TIME}", re.I),
    re.compile(rf"\b\d{{4}}-\d{{2}}-\d{{2}}(?:[ T]\d{{2}}:\d{{2}})?", re.I),
]


class OfflineExtractor:
    name = "offline-rules"

    def extract(self, text: str) -> list[Candidate]:
        found = []
        for field, rule in FACT_RULES.items():
            m = rule.search(text)
            if m:
                found.append(Candidate(field, m.group(1), _line_of(text, m.start())))

        seen = set()
        for rule in PERSON_RULES:
            for m in rule.finditer(text):
                name = m.group(1).strip()
                if name.lower() not in seen:
                    seen.add(name.lower())
                    found.append(Candidate("person_name", name, _line_of(text, m.start(1))))

        for line in text.splitlines():
            field = next((f for f, kw in DATE_KEYWORDS if kw.search(line)), None)
            if not field:
                continue
            for pattern in DATE_PATTERNS:
                for m in pattern.finditer(line):
                    value = re.sub(r"\s*@\s*", " ", m.group(0)).replace(" at ", " ")
                    found.append(Candidate(field, value, line.strip()))
        return found


def _line_of(text: str, pos: int) -> str:
    start = text.rfind("\n", 0, pos) + 1
    end = text.find("\n", pos)
    return text[start: end if end != -1 else len(text)].strip()
