from typing import Protocol

from app.models import EmailMessage, ExtractedRequest


class ExtractionError(Exception):
    """Permanent failure: retrying the same input will not help."""


class TransientError(Exception):
    """Temporary failure (rate limit, timeout, 5xx): safe to retry."""


class Extractor(Protocol):
    def extract(self, message: EmailMessage) -> ExtractedRequest: ...


def format_email(message: EmailMessage) -> str:
    return f"From: {message.sender}\nSubject: {message.subject}\n\n{message.body}"
