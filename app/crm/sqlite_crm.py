"""Mock CRM backed by SQLite. Behaves like a real CRM: contacts + linked email threads."""
import sqlite3
from datetime import datetime, timezone
from typing import List, Optional

from app.models import FIELD_NAMES, ExtractedRequest

from .base import Contact, CRMError

SCHEMA = """
CREATE TABLE IF NOT EXISTS contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE,
    name TEXT, company TEXT, phone TEXT, request_type TEXT, summary TEXT, budget TEXT,
    needs_review INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS contact_threads (
    thread_id TEXT PRIMARY KEY,
    contact_id INTEGER NOT NULL REFERENCES contacts(id)
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class SQLiteCRM:
    def __init__(self, path: str):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def _row_to_contact(self, row) -> Optional[Contact]:
        if row is None:
            return None
        data = dict(row)
        data["needs_review"] = bool(data["needs_review"])
        return Contact(**data)

    def find_by_thread(self, thread_id: str) -> Optional[Contact]:
        row = self.conn.execute(
            "SELECT c.* FROM contacts c JOIN contact_threads t ON t.contact_id = c.id "
            "WHERE t.thread_id = ?", (thread_id,)
        ).fetchone()
        return self._row_to_contact(row)

    def find_by_email(self, email: str) -> Optional[Contact]:
        row = self.conn.execute("SELECT * FROM contacts WHERE email = ?", (email.lower(),)).fetchone()
        return self._row_to_contact(row)

    def create(self, request: ExtractedRequest, thread_id: str, needs_review: bool) -> int:
        now = _now()
        values = [getattr(request, f) for f in FIELD_NAMES]
        try:
            with self.conn:
                cur = self.conn.execute(
                    f"INSERT INTO contacts ({', '.join(FIELD_NAMES)}, needs_review, created_at, updated_at) "
                    f"VALUES ({', '.join('?' * len(FIELD_NAMES))}, ?, ?, ?)",
                    (*values, int(needs_review), now, now),
                )
                contact_id = cur.lastrowid
                self._link_thread(thread_id, contact_id)
        except sqlite3.Error as e:
            raise CRMError(str(e)) from e
        return contact_id

    def update(self, contact_id: int, request: ExtractedRequest, thread_id: str, needs_review: bool) -> None:
        # Only overwrite fields the new email actually contains; never erase known data.
        updates = {f: getattr(request, f) for f in FIELD_NAMES if getattr(request, f)}
        updates.pop("email", None)  # email is the contact's identity; keep the original
        try:
            with self.conn:
                if updates:
                    sets = ", ".join(f"{k} = ?" for k in updates)
                    self.conn.execute(
                        f"UPDATE contacts SET {sets}, updated_at = ? WHERE id = ?",
                        (*updates.values(), _now(), contact_id),
                    )
                if needs_review:
                    self.conn.execute("UPDATE contacts SET needs_review = 1 WHERE id = ?", (contact_id,))
                self._link_thread(thread_id, contact_id)
        except sqlite3.Error as e:
            raise CRMError(str(e)) from e

    def list_contacts(self) -> List[Contact]:
        rows = self.conn.execute("SELECT * FROM contacts ORDER BY id").fetchall()
        return [self._row_to_contact(r) for r in rows]

    def _link_thread(self, thread_id: str, contact_id: int) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO contact_threads (thread_id, contact_id) VALUES (?, ?)",
            (thread_id, contact_id),
        )
