# Gmail-to-CRM AI Workflow

[![CI](https://github.com/denizkaan-dev/gmail-crm-workflow/actions/workflows/ci.yml/badge.svg)](https://github.com/denizkaan-dev/gmail-crm-workflow/actions/workflows/ci.yml)

> **Demo project.** A working prototype of a common small-business automation: turn incoming customer emails into clean CRM records, reliably and without duplicates.

The workflow reads a Gmail inbox, extracts structured fields from each customer request (with an LLM or an offline rule-based extractor), and creates or updates a contact in a CRM.

```mermaid
flowchart LR
    A[Gmail inbox] --> B{Already processed?<br/>message id}
    B -- yes --> S[Skip]
    B -- no --> C[Extract fields<br/>LLM structured output]
    C -- temporary error --> C
    C --> D{Required fields<br/>present?}
    D -- no --> E[Save + flag<br/>needs review]
    D -- yes --> F[Find contact<br/>by thread or email]
    E --> F
    F -- found --> G[Update contact]
    F -- not found --> H[Create contact]
```

## Features

- **Duplicate protection.** Every Gmail message id is claimed atomically before processing. Re-syncs, restarts or a second worker never create duplicate records.
- **Thread-aware updates.** A reply in the same Gmail thread updates the existing contact. A new thread from a known email address also updates that contact.
- **Structured extraction.** Claude (tool use) or OpenAI (JSON schema, strict mode) return validated JSON. The model is told to return `null` instead of guessing.
- **Missing fields are not failures.** If name, email or request type is missing, the record is still saved and flagged `needs_review` for a human.
- **Error handling.** Temporary API errors (rate limits, timeouts, 5xx) are retried with exponential backoff. Permanent errors mark the message `failed`; failed messages are retried automatically on the next run.
- **Crash safety.** A message stuck in `processing` (e.g. the process was killed) becomes retryable after 10 minutes.
- **Swappable CRM.** The CRM sits behind a small adapter interface (`find_by_thread`, `find_by_email`, `create`, `update`). The included SQLite mock can be replaced with HubSpot, Pipedrive, etc.
- **Read-only Gmail access.** Uses the `gmail.readonly` scope; the inbox is never modified.

Extracted fields: `name`, `email`, `company`, `phone`, `request_type` (quote / support / demo / other), `summary`, `budget`.

## Quick start (demo mode, no credentials needed)

Requires Python 3.10+.

```bash
python -m app run          # process the sample emails in samples/emails.json
python -m app contacts     # show the CRM records
python -m app status       # show what happened to each message
python -m app run          # run again: everything is skipped as duplicate
python -m app reset        # clear local data
```

Expected result of the first run:

```
Summary: created=3, skipped_duplicate=1, updated=2, needs_review=1
```

The sample set covers: a new request, a follow-up in the same thread, a new thread from the same customer, a duplicate delivery of the same message, and a vague email with missing fields.

## Using an LLM for extraction

```bash
pip install -r requirements.txt
cp .env.example .env       # add ANTHROPIC_API_KEY or OPENAI_API_KEY
python -m app run --extractor anthropic
python -m app run --extractor openai
```

The rule-based extractor (`--extractor rules`, default) works offline and is used by the tests. The LLM extractors handle free-form emails much better.

## Connecting a real Gmail inbox

1. In Google Cloud Console, create a project and enable the **Gmail API**.
2. Configure the OAuth consent screen (External, add your address as a test user).
3. Create an **OAuth client ID** of type *Desktop app* and download it as `credentials.json` into the project folder.
4. Run:

   ```bash
   python -m app run --source gmail --extractor anthropic
   ```

   A browser window opens once for consent; the token is saved to `token.json`.

Control which messages are processed with `GMAIL_QUERY` (standard Gmail search syntax, default `in:inbox newer_than:7d`). Run the command on a schedule (cron, Task Scheduler, a cloud job) to keep the CRM in sync.

## Tests

```bash
pip install pytest
python -m pytest -q
```

Covered: duplicate messages, same-thread updates, same-email updates, missing-field review flag, retry on temporary errors, failure after too many retries, retrying failed messages, LLM output normalization, Gmail payload parsing, and an end-to-end run of the sample set.

## Project structure

```
app/
  pipeline.py            # orchestration: dedupe -> extract -> validate -> CRM upsert
  store.py               # processed-message tracking (duplicate protection)
  models.py              # data models, required fields, output normalization
  extractors/
    llm.py               # Claude + OpenAI structured-output extractors
    rules.py             # offline regex extractor
  crm/
    base.py              # CRM adapter interface
    sqlite_crm.py        # mock CRM
  sources/
    gmail_source.py      # Gmail API reader + MIME parsing
    file_source.py       # sample email loader
  cli.py                 # command-line interface
samples/emails.json      # demo inbox
tests/                   # pytest suite
docs/WALKTHROUGH.md      # written walkthrough
```

## Status

Demo / prototype.

- **CI:** every push runs the tests and replays the quick start on Python 3.10, 3.12 and 3.14.
- **Verified:** the full pipeline on the sample inbox, using the offline extractor and the SQLite mock CRM (10 automated tests, plus the quick start above).
- **Unit-tested with sample payloads, not against live services:** Gmail message parsing and LLM output normalization.
- **Needs your own credentials to try:** reading a real Gmail inbox, and the Claude / OpenAI extractors.

## Production next steps

Not included in this prototype: hosting and scheduling, a real CRM adapter, Google OAuth app verification for non-test users, and a review UI for flagged records.

## License

MIT. See [LICENSE](LICENSE).
