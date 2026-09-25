"""Loads sample emails from JSON so the workflow can be demoed without Gmail credentials."""
import json
from typing import List

from app.models import EmailMessage


def load_messages(path: str) -> List[EmailMessage]:
    with open(path, encoding="utf-8") as f:
        return [EmailMessage(**item) for item in json.load(f)]
