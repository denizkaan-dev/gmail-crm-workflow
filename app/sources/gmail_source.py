"""Reads messages from Gmail with a read-only scope. Nothing in the inbox is modified."""
import base64
import html
import os
import re
from typing import Iterator

from app.models import EmailMessage

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]


def get_service(credentials_path: str = "credentials.json", token_path: str = "token.json"):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    creds = None
    if os.path.exists(token_path):
        creds = Credentials.from_authorized_user_file(token_path, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(credentials_path, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(token_path, "w") as f:
            f.write(creds.to_json())
    return build("gmail", "v1", credentials=creds)


class GmailSource:
    def __init__(self, service, query: str = "in:inbox newer_than:7d", max_results: int = 50):
        self.service = service
        self.query = query
        self.max_results = max_results

    def fetch(self) -> Iterator[EmailMessage]:
        users = self.service.users().messages()
        page_token, fetched = None, 0
        while fetched < self.max_results:
            resp = users.list(userId="me", q=self.query, pageToken=page_token,
                              maxResults=min(100, self.max_results - fetched)).execute()
            for ref in resp.get("messages", []):
                full = users.get(userId="me", id=ref["id"], format="full").execute()
                fetched += 1
                yield parse_message(full)
            page_token = resp.get("nextPageToken")
            if not page_token:
                break


def parse_message(raw: dict) -> EmailMessage:
    payload = raw.get("payload", {})
    headers = {h["name"].lower(): h["value"] for h in payload.get("headers", [])}
    return EmailMessage(
        message_id=raw["id"],
        thread_id=raw["threadId"],
        sender=headers.get("from", ""),
        subject=headers.get("subject", ""),
        body=_extract_body(payload),
        received_at=headers.get("date", ""),
    )


def _decode(data: str) -> str:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", errors="replace")


def _extract_body(payload: dict) -> str:
    """Prefer text/plain; fall back to stripped text/html."""
    plain, rich = [], []

    def walk(part):
        mime = part.get("mimeType", "")
        data = part.get("body", {}).get("data")
        if data and mime == "text/plain":
            plain.append(_decode(data))
        elif data and mime == "text/html":
            rich.append(_decode(data))
        for sub in part.get("parts", []) or []:
            walk(sub)

    walk(payload)
    if plain:
        return "\n".join(plain).strip()
    if rich:
        text = re.sub(r"<(br|/p|/div)\s*/?>", "\n", "\n".join(rich), flags=re.IGNORECASE)
        return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()
    return ""
