"""CRM adapter interface. Swap SQLiteCRM for a HubSpot/Pipedrive adapter with the same methods."""
from dataclasses import dataclass
from typing import Optional, Protocol

from app.models import ExtractedRequest


class CRMError(Exception):
    """Raised when the CRM rejects a write or is unreachable."""


@dataclass
class Contact:
    id: int
    email: Optional[str]
    name: Optional[str]
    company: Optional[str]
    phone: Optional[str]
    request_type: Optional[str]
    summary: Optional[str]
    budget: Optional[str]
    needs_review: bool
    created_at: str
    updated_at: str


class CRMAdapter(Protocol):
    def find_by_thread(self, thread_id: str) -> Optional[Contact]: ...
    def find_by_email(self, email: str) -> Optional[Contact]: ...
    def create(self, request: ExtractedRequest, thread_id: str, needs_review: bool) -> int: ...
    def update(self, contact_id: int, request: ExtractedRequest, thread_id: str, needs_review: bool) -> None: ...
