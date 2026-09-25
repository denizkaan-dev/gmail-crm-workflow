import base64

import pytest

from app.crm import SQLiteCRM
from app.extractors import ExtractionError, TransientError
from app.extractors.rules import RuleExtractor
from app.models import EmailMessage, clean_request
from app.pipeline import Pipeline
from app.sources.file_source import load_messages
from app.sources.gmail_source import parse_message
from app.store import MessageStore


def msg(mid, thread="t1", sender="Ana Lee <ana@acme.com>", body="We need a quote. Budget: $500"):
    return EmailMessage(message_id=mid, thread_id=thread, sender=sender, subject="Hello", body=body)


@pytest.fixture
def env(tmp_path):
    crm = SQLiteCRM(str(tmp_path / "crm.db"))
    store = MessageStore(str(tmp_path / "wf.db"))
    return crm, store


def make_pipeline(env, extractor=None):
    crm, store = env
    return Pipeline(extractor or RuleExtractor(), crm, store, sleep=lambda _: None)


class Flaky:
    """Fails with a temporary error N times, then succeeds."""
    def __init__(self, failures):
        self.failures, self.calls = failures, 0

    def extract(self, message):
        self.calls += 1
        if self.calls <= self.failures:
            raise TransientError("rate limited")
        return RuleExtractor().extract(message)


class Broken:
    def extract(self, message):
        raise ExtractionError("invalid response")


def test_same_message_is_processed_once(env):
    p = make_pipeline(env)
    assert p.process(msg("m1")).outcome == "created"
    assert p.process(msg("m1")).outcome == "skipped_duplicate"
    assert len(env[0].list_contacts()) == 1


def test_follow_up_in_same_thread_updates_contact(env):
    p = make_pipeline(env)
    first = p.process(msg("m1"))
    second = p.process(msg("m2", body="My phone is +1 415 555 0100"))
    assert second.outcome == "updated" and second.contact_id == first.contact_id
    contact = env[0].list_contacts()[0]
    assert contact.phone == "+1 415 555 0100"
    assert contact.budget == "$500"  # earlier data is kept, not erased


def test_new_thread_from_same_email_updates_contact(env):
    p = make_pipeline(env)
    p.process(msg("m1", thread="t1"))
    assert p.process(msg("m2", thread="t2", body="Can we book a demo?")).outcome == "updated"
    assert len(env[0].list_contacts()) == 1


def test_missing_fields_are_flagged_for_review(env):
    p = make_pipeline(env)
    result = p.process(msg("m1", sender="info@shop.com", body="Please get back to me."))
    assert result.outcome == "created" and result.needs_review
    assert set(result.missing) == {"name", "request_type"}
    assert env[1].get("m1")["status"] == "needs_review"


def test_temporary_errors_are_retried(env):
    extractor = Flaky(failures=2)
    result = make_pipeline(env, extractor).process(msg("m1"))
    assert result.outcome == "created" and extractor.calls == 3


def test_too_many_temporary_errors_marks_failed(env):
    result = make_pipeline(env, Flaky(failures=5)).process(msg("m1"))
    assert result.outcome == "failed"
    assert env[1].get("m1")["status"] == "failed"


def test_failed_message_can_be_retried_later(env):
    make_pipeline(env, Broken()).process(msg("m1"))
    assert env[1].get("m1")["status"] == "failed"
    result = make_pipeline(env).process(msg("m1"))
    assert result.outcome == "created"
    assert env[1].get("m1")["attempts"] == 2


def test_demo_samples_end_to_end(env):
    results = make_pipeline(env).run(load_messages("samples/emails.json"))
    outcomes = [r.outcome for r in results]
    assert outcomes.count("skipped_duplicate") == 1
    contacts = env[0].list_contacts()
    assert len(contacts) == 3  # Sarah (3 emails, 2 threads), John, unknown sender
    assert sum(c.needs_review for c in contacts) == 1


def test_llm_output_is_normalized():
    req = clean_request({"name": "  Ana ", "email": "ANA@Acme.com", "request_type": "Partnership",
                         "budget": "", "unexpected": "ignored"})
    assert req.name == "Ana" and req.email == "ana@acme.com"
    assert req.request_type == "other" and req.budget is None


def test_gmail_message_parsing():
    encoded = base64.urlsafe_b64encode(b"Hello there").decode().rstrip("=")
    raw = {
        "id": "abc", "threadId": "t9",
        "payload": {
            "mimeType": "multipart/alternative",
            "headers": [{"name": "From", "value": "Ana <ana@acme.com>"},
                        {"name": "Subject", "value": "Hi"}],
            "parts": [{"mimeType": "text/plain", "body": {"data": encoded}},
                      {"mimeType": "text/html", "body": {"data": encoded}}],
        },
    }
    m = parse_message(raw)
    assert (m.message_id, m.thread_id, m.body, m.subject) == ("abc", "t9", "Hello there", "Hi")
