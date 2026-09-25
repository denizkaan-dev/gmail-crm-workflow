"""Tracks which Gmail messages were processed. This is the duplicate-protection layer."""
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import List, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS processed_messages (
    message_id TEXT PRIMARY KEY,
    thread_id TEXT NOT NULL,
    status TEXT NOT NULL,          -- processing | done | needs_review | failed
    attempts INTEGER NOT NULL DEFAULT 1,
    contact_id INTEGER,
    error TEXT,
    updated_at TEXT NOT NULL
);
"""

# A message stuck in "processing" longer than this (e.g. the process crashed) can be retried.
STALE_AFTER = timedelta(minutes=10)


def _now() -> datetime:
    return datetime.now(timezone.utc)


class MessageStore:
    def __init__(self, path: str):
        self.conn = sqlite3.connect(path, isolation_level=None)  # autocommit; we manage transactions
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def claim(self, message_id: str, thread_id: str) -> bool:
        """Atomically claim a message. Returns False if it was already handled."""
        now = _now()
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            row = self.conn.execute(
                "SELECT status, updated_at FROM processed_messages WHERE message_id = ?", (message_id,)
            ).fetchone()
            if row is None:
                self.conn.execute(
                    "INSERT INTO processed_messages (message_id, thread_id, status, updated_at) "
                    "VALUES (?, ?, 'processing', ?)",
                    (message_id, thread_id, now.isoformat()),
                )
                claimed = True
            else:
                stale = (
                    row["status"] == "processing"
                    and now - datetime.fromisoformat(row["updated_at"]) > STALE_AFTER
                )
                claimed = row["status"] == "failed" or stale
                if claimed:
                    self.conn.execute(
                        "UPDATE processed_messages SET status = 'processing', attempts = attempts + 1, "
                        "error = NULL, updated_at = ? WHERE message_id = ?",
                        (now.isoformat(), message_id),
                    )
            self.conn.execute("COMMIT")
            return claimed
        except Exception:
            self.conn.execute("ROLLBACK")
            raise

    def mark(self, message_id: str, status: str, contact_id: Optional[int] = None,
             error: Optional[str] = None) -> None:
        self.conn.execute(
            "UPDATE processed_messages SET status = ?, contact_id = ?, error = ?, updated_at = ? "
            "WHERE message_id = ?",
            (status, contact_id, error, _now().isoformat(), message_id),
        )

    def get(self, message_id: str) -> Optional[dict]:
        row = self.conn.execute(
            "SELECT * FROM processed_messages WHERE message_id = ?", (message_id,)
        ).fetchone()
        return dict(row) if row else None

    def all(self) -> List[dict]:
        rows = self.conn.execute("SELECT * FROM processed_messages ORDER BY updated_at").fetchall()
        return [dict(r) for r in rows]
