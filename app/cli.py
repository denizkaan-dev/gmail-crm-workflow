import argparse
import logging
import os
import shutil

from app.crm import SQLiteCRM
from app.extractors import build_extractor
from app.pipeline import Pipeline
from app.store import MessageStore

DATA_DIR = os.getenv("DATA_DIR", "data")


def _load_env():
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass


def cmd_run(args):
    os.makedirs(DATA_DIR, exist_ok=True)
    crm = SQLiteCRM(os.path.join(DATA_DIR, "mock_crm.db"))
    store = MessageStore(os.path.join(DATA_DIR, "workflow.db"))
    pipeline = Pipeline(build_extractor(args.extractor), crm, store)

    if args.source == "demo":
        from app.sources.file_source import load_messages
        messages = load_messages(args.samples)
    else:
        from app.sources.gmail_source import GmailSource, get_service
        messages = GmailSource(get_service(), query=os.getenv("GMAIL_QUERY", "in:inbox newer_than:7d")).fetch()

    results = pipeline.run(messages)
    counts = {}
    for r in results:
        counts[r.outcome] = counts.get(r.outcome, 0) + 1
    review = sum(r.needs_review for r in results)
    print("\nSummary: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items()))
          + f", needs_review={review}")


def cmd_contacts(_args):
    crm = SQLiteCRM(os.path.join(DATA_DIR, "mock_crm.db"))
    contacts = crm.list_contacts()
    if not contacts:
        print("No contacts yet. Run: python -m app run")
        return
    for c in contacts:
        flag = "  [NEEDS REVIEW]" if c.needs_review else ""
        print(f"#{c.id} {c.name or '-'} <{c.email or '-'}>{flag}")
        print(f"    company={c.company or '-'}  type={c.request_type or '-'}  "
              f"phone={c.phone or '-'}  budget={c.budget or '-'}")
        print(f"    summary: {c.summary or '-'}")


def cmd_status(_args):
    store = MessageStore(os.path.join(DATA_DIR, "workflow.db"))
    for row in store.all():
        err = f"  error: {row['error']}" if row["error"] else ""
        print(f"{row['message_id']:<12} thread={row['thread_id']:<10} {row['status']:<13} "
              f"attempts={row['attempts']} contact={row['contact_id']}{err}")


def cmd_reset(_args):
    shutil.rmtree(DATA_DIR, ignore_errors=True)
    print(f"Removed {DATA_DIR}/")


def main():
    _load_env()
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(levelname)-7s %(message)s")

    parser = argparse.ArgumentParser(prog="python -m app", description="Gmail-to-CRM AI workflow")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="process new emails")
    run.add_argument("--source", choices=["demo", "gmail"], default="demo")
    run.add_argument("--extractor", choices=["rules", "anthropic", "openai"], default="rules")
    run.add_argument("--samples", default="samples/emails.json")
    run.set_defaults(func=cmd_run)

    sub.add_parser("contacts", help="list CRM contacts").set_defaults(func=cmd_contacts)
    sub.add_parser("status", help="show processed messages").set_defaults(func=cmd_status)
    sub.add_parser("reset", help="delete local demo data").set_defaults(func=cmd_reset)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
