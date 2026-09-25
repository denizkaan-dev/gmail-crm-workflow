# Walkthrough

This document explains how the workflow behaves, using the sample inbox in `samples/emails.json`.

## 1. The sample inbox

| Message | Thread | From | What it tests |
|---|---|---|---|
| msg-001 | thr-A | Sarah Miller | New quote request with company and budget |
| msg-002 | thr-A | Sarah Miller | Follow-up in the same thread, adds a phone number |
| msg-003 | thr-B | John Carter | Support request from a new customer |
| msg-001 | thr-A | Sarah Miller | Same message delivered again (duplicate) |
| msg-004 | thr-C | info@lakeside-shop.com | Vague email, no name, no request type |
| msg-005 | thr-D | Sarah Miller | New thread from an existing customer |

## 2. First run

```
$ python -m app run
INFO    created msg-001 -> contact 1
INFO    updated msg-002 -> contact 1
INFO    created msg-003 -> contact 2
INFO    skip msg-001: already processed
INFO    created msg-004 -> contact 3 (needs review, missing: name, request_type)
INFO    updated msg-005 -> contact 1

Summary: created=3, skipped_duplicate=1, updated=2, needs_review=1
```

What happened:

- **msg-001** created Sarah's contact.
- **msg-002** is in the same thread, so it updated Sarah's contact with her phone number. Her budget from the first email was kept, because updates never erase known data.
- **msg-001 (again)** was skipped. Its message id was already recorded.
- **msg-004** had no name and no clear request type. It was saved anyway and flagged for review, so no customer email is lost.
- **msg-005** started a new thread, but the email address matched Sarah, so it updated her contact instead of creating a second one.

## 3. Resulting CRM records

```
$ python -m app contacts
#1 Sarah Miller <sarah@brightbakery.com>
    company=Bright Bakery  type=demo  phone=+1 415 555 0142  budget=$2,000
    summary: Before we decide, could we book a demo of the ordering page next week?
#2 John Carter <john.carter@northfield.io>
    company=Northfield Analytics  type=support  phone=-  budget=-
    summary: The CSV export button has not been working since yesterday. We get an error page every time.
#3 - <info@lakeside-shop.com>  [NEEDS REVIEW]
    company=-  type=-  phone=-  budget=-
    summary: Please get back to me when you can.
```

Three contacts from six emails: no duplicates, and all information from Sarah's three emails merged into one record.

## 4. Running again

```
$ python -m app run
Summary: skipped_duplicate=6, needs_review=0
```

Nothing is processed twice. This is what makes it safe to run the workflow on a schedule, or to re-sync the same Gmail date range.

## 5. How duplicate protection works

Before any work, the pipeline *claims* the Gmail message id in `processed_messages` inside a database transaction. Only one process can claim an id. The status then moves to `done`, `needs_review` or `failed`.

- `done` / `needs_review`: never processed again.
- `failed`: retried on the next run (the attempt counter increases).
- `processing` for more than 10 minutes: treated as a crashed run and retried. Because contacts are matched by thread id and email, a retry updates the existing record instead of creating a new one.

## 6. Error handling

| Situation | Behavior |
|---|---|
| Rate limit, timeout, 5xx from the LLM API | Retried up to 3 times with backoff (1s, 2s) |
| Still failing after retries | Message marked `failed`, error saved, retried on next run |
| Invalid or unparseable model output | Marked `failed` with the error message |
| CRM write fails | Marked `failed`; nothing half-written thanks to transactions |
| Required fields missing | Saved and flagged `needs_review` |

Check any message's history with `python -m app status`.
