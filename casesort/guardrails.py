"""Controls that keep CaseSort inside its operational role (FR-11, FR-12, NFR-07).

CaseSort shows facts, dates, flags and tasks. It never shows legal advice,
case value or a recommended legal action, and it never contacts anyone.
"""

import re

# Phrases that would mean the system is giving legal advice, valuing a case
# or recommending a legal action. Checked against every AI-produced value
# and, in the tests, against every rendered page.
PROHIBITED_PATTERNS = [
    r"\bsettle(?:ment)? (?:for|offer|value|amount)\b",
    r"\bcase (?:is )?worth\b",
    r"\bcase value\b",
    r"\bclaim value\b",
    r"\bliab(?:le|ility) (?:is|was|for)\b",
    r"\bstrong case\b",
    r"\bweak case\b",
    r"\byou should (?:sue|settle|accept|reject|file)\b",
    r"\bwe (?:recommend|advise)\b",
    r"\blegal advice:\b",
    r"\bnegotiation strategy\b",
]
_PROHIBITED = [re.compile(p, re.IGNORECASE) for p in PROHIBITED_PATTERNS]

# The only network host the code base is allowed to call (the optional
# Claude extractor). There is no email, SMS, phone or calendar client.
ALLOWED_OUTBOUND_HOSTS = ("api.anthropic.com",)


def find_prohibited(text: str) -> list[str]:
    return [m.group(0) for p in _PROHIBITED for m in p.finditer(text or "")]


def is_allowed(text: str) -> bool:
    return not find_prohibited(text)
