import logging
import time
from email.utils import parseaddr
from typing import Callable, Iterable, List

from app.crm import CRMAdapter, CRMError
from app.extractors import ExtractionError, Extractor, TransientError
from app.models import EmailMessage, ExtractedRequest, ProcessResult
from app.store import MessageStore

log = logging.getLogger(__name__)


class Pipeline:
    def __init__(self, extractor: Extractor, crm: CRMAdapter, store: MessageStore,
                 max_retries: int = 3, backoff_seconds: float = 1.0,
                 sleep: Callable[[float], None] = time.sleep):
        self.extractor = extractor
        self.crm = crm
        self.store = store
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds
        self.sleep = sleep

    def run(self, messages: Iterable[EmailMessage]) -> List[ProcessResult]:
        return [self.process(m) for m in messages]

    def process(self, message: EmailMessage) -> ProcessResult:
        mid = message.message_id

        # 1. Duplicate protection: each Gmail message id is handled once.
        if not self.store.claim(mid, message.thread_id):
            log.info("skip %s: already processed", mid)
            return ProcessResult(mid, "skipped_duplicate")

        # 2. Extract structured fields (retry temporary API errors).
        try:
            request = self._extract_with_retry(message)
        except (ExtractionError, TransientError) as e:
            return self._fail(mid, f"extraction: {e}")

        self._fill_from_sender(request, message.sender)
        missing = request.missing_fields()
        needs_review = bool(missing)

        # 3. Create or update the CRM record (same thread or same email -> same contact).
        try:
            contact = self.crm.find_by_thread(message.thread_id)
            if contact is None and request.email:
                contact = self.crm.find_by_email(request.email)
            if contact:
                self.crm.update(contact.id, request, message.thread_id, needs_review)
                contact_id, outcome = contact.id, "updated"
            else:
                contact_id = self.crm.create(request, message.thread_id, needs_review)
                outcome = "created"
        except CRMError as e:
            return self._fail(mid, f"crm: {e}")

        self.store.mark(mid, "needs_review" if needs_review else "done", contact_id=contact_id)
        log.info("%s %s -> contact %s%s", outcome, mid, contact_id,
                 f" (needs review, missing: {', '.join(missing)})" if missing else "")
        return ProcessResult(mid, outcome, contact_id, needs_review, missing)

    def _extract_with_retry(self, message: EmailMessage) -> ExtractedRequest:
        for attempt in range(1, self.max_retries + 1):
            try:
                return self.extractor.extract(message)
            except TransientError as e:
                if attempt == self.max_retries:
                    raise
                delay = self.backoff_seconds * 2 ** (attempt - 1)
                log.warning("temporary error on %s (attempt %d): %s; retrying in %.1fs",
                            message.message_id, attempt, e, delay)
                self.sleep(delay)
        raise AssertionError("unreachable")

    @staticmethod
    def _fill_from_sender(request: ExtractedRequest, sender: str) -> None:
        name, address = parseaddr(sender)
        request.email = request.email or (address.lower() if "@" in address else None)
        request.name = request.name or name or None

    def _fail(self, message_id: str, error: str) -> ProcessResult:
        log.error("failed %s: %s", message_id, error)
        self.store.mark(message_id, "failed", error=error)
        return ProcessResult(message_id, "failed", error=error)
