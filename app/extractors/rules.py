"""Offline, regex-based extractor. Used for the demo and tests (no API key needed)."""
import re
from email.utils import parseaddr

from app.models import EmailMessage, ExtractedRequest, clean_request

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"\+?\d[\d\s().-]{7,}\d")
BUDGET_RE = re.compile(
    r"budget[^\n$€£\d]*([$€£]\s?[\d.,]+\s?k?|[\d.,]+\s?(?:usd|eur|try|k))", re.IGNORECASE
)
COMPANY_RES = [
    re.compile(r"company:\s*(.+)", re.IGNORECASE),
    re.compile(r"\b(?:I'm|I am|we are|we're)\s+(?:\w+\s+){0,2}from\s+([A-Z][\w&' ]+?)(?:[,.!\n]|$)"),
]
TYPE_KEYWORDS = [
    ("quote", ("quote", "pricing", "price", "estimate", "cost")),
    ("demo", ("demo", "walkthrough of your product")),
    ("support", ("not working", "error", "bug", "issue", "problem", "broken")),
]
GREETINGS = ("hi", "hello", "hey", "dear", "good morning", "good afternoon")


class RuleExtractor:
    def extract(self, message: EmailMessage) -> ExtractedRequest:
        text = f"{message.subject}\n{message.body}"
        lower = text.lower()
        sender_name, sender_email = parseaddr(message.sender)

        data = {
            "name": sender_name or self._name_from_body(message.body),
            "email": sender_email or self._first(EMAIL_RE, message.body),
            "phone": self._first(PHONE_RE, message.body),
            "budget": (self._group(BUDGET_RE, text) or "").strip().rstrip(".,") or None,
            "company": next((m.group(1) for r in COMPANY_RES if (m := r.search(message.body))), None),
            "request_type": next(
                (t for t, words in TYPE_KEYWORDS if any(w in lower for w in words)), None
            ),
            "summary": self._summary(message.body),
        }
        return clean_request(data)

    @staticmethod
    def _first(pattern, text):
        m = pattern.search(text)
        return m.group(0) if m else None

    @staticmethod
    def _group(pattern, text):
        m = pattern.search(text)
        return m.group(1) if m else None

    @staticmethod
    def _name_from_body(body):
        m = re.search(r"(?:my name is|name:)\s*([A-Z][a-z]+(?: [A-Z][a-z]+)?)", body)
        return m.group(1) if m else None

    @staticmethod
    def _summary(body):
        for line in body.splitlines():
            line = line.strip()
            if line and not line.lower().rstrip(",!").startswith(GREETINGS):
                return line[:200]
        return None
