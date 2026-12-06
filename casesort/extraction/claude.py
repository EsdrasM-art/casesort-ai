"""Claude extractor (optional). Turn on with CASESORT_EXTRACTOR=claude.

Sends the document text to the Anthropic Messages API and asks for candidate
facts and dates as JSON, each with an exact quote from the document. The
answer goes through the same checks as the offline extractor, so a quote the
model made up is dropped. If the call fails or the reply is not valid JSON,
the offline rules are used instead and the fallback is logged.

Use only with synthetic data, or with a provider the firm has approved for
client data (NFR-03).
"""

import json
import urllib.error
import urllib.request

from .base import Candidate

API_URL = "https://api.anthropic.com/v1/messages"

PROMPT = """You extract information from one document in a personal-injury law office.
Return ONLY a JSON array. Each item: {"field": ..., "value": ..., "source_quote": ...}

Allowed fields:
- client_name, matter_number (format like 2026-PI-0141), matter_type
- person_name: each individual the document is about (patient, plaintiff,
  claimant, insured, witness), one item per person
- next_appointment: an upcoming client appointment (medical or office)
- hearing_date: a court hearing or mediation
- filing_deadline: a filing or response deadline

Rules:
- Dates as "YYYY-MM-DD HH:MM" (24h); use 09:00 if no time is given.
- source_quote must be copied exactly from the document, one line or less.
- Only include dates of future events, not past visits or past incidents.
- Do not add opinions, advice, or anything about case value or liability.
- If nothing applies, return [].

Document:
<<<
{text}
>>>"""


class ClaudeExtractor:
    def __init__(self, api_key, model, fallback, timeout=30):
        self.api_key = api_key
        self.model = model
        self.fallback = fallback
        self.timeout = timeout
        self.name = f"claude:{model}"
        self.last_error = None

    def _call(self, text: str) -> str:
        body = json.dumps({
            "model": self.model,
            "max_tokens": 1024,
            "messages": [{"role": "user", "content": PROMPT.replace("{text}", text[:20000])}],
        }).encode()
        req = urllib.request.Request(API_URL, data=body, method="POST", headers={
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        })
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            payload = json.loads(resp.read())
        return "".join(b.get("text", "") for b in payload.get("content", []))

    def extract(self, text: str) -> list[Candidate]:
        self.last_error = None
        try:
            reply = self._call(text)
            return parse_reply(reply)
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError) as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            return self.fallback.extract(text)


def parse_reply(reply: str) -> list[Candidate]:
    """Read the model's JSON array. Raises ValueError if it is not one."""
    start, end = reply.find("["), reply.rfind("]")
    if start == -1 or end == -1:
        raise ValueError("no JSON array in reply")
    items = json.loads(reply[start:end + 1])
    if not isinstance(items, list):
        raise ValueError("reply is not a list")
    return [
        Candidate(str(i.get("field", "")), str(i.get("value", "")), str(i.get("source_quote", "")))
        for i in items if isinstance(i, dict)
    ]
