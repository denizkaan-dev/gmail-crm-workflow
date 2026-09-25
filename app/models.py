from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

REQUEST_TYPES = ("quote", "support", "demo", "other")

# A request without these fields is still saved, but flagged for human review.
REQUIRED_FIELDS = ("name", "email", "request_type")

FIELD_NAMES = ("name", "email", "company", "phone", "request_type", "summary", "budget")


@dataclass
class EmailMessage:
    message_id: str  # Gmail message id: stable, used for duplicate protection
    thread_id: str   # Gmail thread id: follow-ups update the same CRM record
    sender: str
    subject: str
    body: str
    received_at: str = ""


@dataclass
class ExtractedRequest:
    name: Optional[str] = None
    email: Optional[str] = None
    company: Optional[str] = None
    phone: Optional[str] = None
    request_type: Optional[str] = None
    summary: Optional[str] = None
    budget: Optional[str] = None

    def missing_fields(self) -> List[str]:
        return [f for f in REQUIRED_FIELDS if not getattr(self, f)]


def clean_request(data: dict) -> ExtractedRequest:
    """Normalize raw extractor output (LLM JSON or rules) into an ExtractedRequest."""
    values = {}
    for key in FIELD_NAMES:
        value = data.get(key)
        if isinstance(value, str):
            value = value.strip() or None
        elif value is not None:
            value = str(value)
        values[key] = value

    if values["email"]:
        values["email"] = values["email"].lower()
    if values["request_type"]:
        rt = values["request_type"].lower()
        values["request_type"] = rt if rt in REQUEST_TYPES else "other"
    return ExtractedRequest(**values)


@dataclass
class ProcessResult:
    message_id: str
    outcome: str  # created | updated | skipped_duplicate | failed
    contact_id: Optional[int] = None
    needs_review: bool = False
    missing: List[str] = field(default_factory=list)
    error: Optional[str] = None
