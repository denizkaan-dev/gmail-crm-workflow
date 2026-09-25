"""LLM extractors that return schema-validated JSON (structured output)."""
import json
import os

from app.models import REQUEST_TYPES, EmailMessage, ExtractedRequest, clean_request

from .base import ExtractionError, TransientError, format_email

_nullable = {"type": ["string", "null"]}

SCHEMA = {
    "type": "object",
    "properties": {
        "name": {**_nullable, "description": "Full name of the person writing"},
        "email": {**_nullable, "description": "Contact email address"},
        "company": {**_nullable, "description": "Company or business name"},
        "phone": {**_nullable, "description": "Phone number as written"},
        "request_type": {"type": ["string", "null"], "enum": [*REQUEST_TYPES, None]},
        "summary": {**_nullable, "description": "One-sentence summary of the request"},
        "budget": {**_nullable, "description": "Budget as written, e.g. '$2,000'"},
    },
    "required": ["name", "email", "company", "phone", "request_type", "summary", "budget"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = (
    "You extract structured data from customer request emails for a CRM. "
    "Only use information present in the email. If a field is not stated, return null. "
    "Never guess or invent values."
)


class AnthropicExtractor:
    def __init__(self, model: str | None = None):
        import anthropic

        self._anthropic = anthropic
        self.client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
        self.model = model or os.getenv("ANTHROPIC_MODEL", "claude-haiku-4-5-20251001")

    def extract(self, message: EmailMessage) -> ExtractedRequest:
        a = self._anthropic
        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=1024,
                system=SYSTEM_PROMPT,
                tools=[{
                    "name": "save_customer_request",
                    "description": "Save the extracted customer request fields.",
                    "input_schema": SCHEMA,
                }],
                tool_choice={"type": "tool", "name": "save_customer_request"},
                messages=[{"role": "user", "content": format_email(message)}],
            )
        except (a.RateLimitError, a.APIConnectionError, a.InternalServerError) as e:
            raise TransientError(str(e)) from e
        except a.APIError as e:
            raise ExtractionError(str(e)) from e

        for block in response.content:
            if block.type == "tool_use":
                return clean_request(block.input)
        raise ExtractionError("Model returned no structured output")


class OpenAIExtractor:
    def __init__(self, model: str | None = None):
        import openai

        self._openai = openai
        self.client = openai.OpenAI()  # reads OPENAI_API_KEY
        self.model = model or os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    def extract(self, message: EmailMessage) -> ExtractedRequest:
        o = self._openai
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": format_email(message)},
                ],
                response_format={
                    "type": "json_schema",
                    "json_schema": {"name": "customer_request", "strict": True, "schema": SCHEMA},
                },
            )
        except (o.RateLimitError, o.APIConnectionError, o.InternalServerError) as e:
            raise TransientError(str(e)) from e
        except o.APIError as e:
            raise ExtractionError(str(e)) from e

        try:
            return clean_request(json.loads(response.choices[0].message.content))
        except (TypeError, json.JSONDecodeError) as e:
            raise ExtractionError(f"Invalid JSON from model: {e}") from e
