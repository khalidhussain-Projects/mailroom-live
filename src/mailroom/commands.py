import json
import os
import sys
import time
import uuid
from datetime import date, timedelta

import httpx

from mailroom.subscribers_and_dates import (
    parse_subscribers,
    count_emails,
    count_group,
    count_joined_since,
    next_send_date,
    find_bad_dates,
    GROUPS,
)
from mailroom.issue import Issue, check_issue
from mailroom.signups import check_signups, missing_columns
from mailroom.sending import build_send_plan, plan_email
from mailroom.delivery import send_with_retries, get_status_with_retries

DATA_FILE = "data/subscribers.csv"
OUTBOX_FOLDER = "outbox"
PLAN_FILE = "outbox/plan.json"


def read_subscribers(path):
    with open(path) as f:
        content = f.read()
    return content


def get_option(words, name):
    # Return the word right after `name`, e.g. "30" for "--since-days 30".
    # Return "" if the option wasn't typed.
    if name in words:
        position = words.index(name)
        if position + 1 < len(words):
            return words[position + 1]
    return ""


def get_run_date(words):
    # The ONLY place that may read today's date.
    text = get_option(words, "--run-date")
    if text:
        return date.fromisoformat(text)
    return date.today()


def show_subscribers(words):
    content = read_subscribers(DATA_FILE)
    subscribers = parse_subscribers(content)
    print(f"Total subscribers: {count_emails(subscribers)}")
    for group in GROUPS:
        print(f"  {group}: {count_group(subscribers, group)}")

    since_days = get_option(words, "--since-days")
    if since_days:
        days = int(since_days)
        run_date = get_run_date(words)
        joined = count_joined_since(subscribers, run_date, days)
        start_date = run_date - timedelta(days=days)
        print(f"Joined in the last {days} days ({start_date} to {run_date}): {joined}")
        for bad in find_bad_dates(subscribers):
            print(f"  Skipped bad date for {bad}")


def show_next_send(words):
    run_date = get_run_date(words)
    print(f"Next send: {next_send_date(run_date)}")


def run_check(words):
    # uv run mailroom check issues/issue-01.md
    if len(words) < 2:
        print("Usage: uv run mailroom check <issue file>")
        sys.exit(1)

    text = read_subscribers(words[1])  # reads any text file, not just subscribers
    issue = Issue(text)
    problems = check_issue(issue)
    if problems:
        for problem in problems:
            print(problem)
        sys.exit(1)  # exit code 1: something is wrong
    print("OK")
    sys.exit(0)  # exit code 0: all good


def run_import(words):
    # uv run mailroom import data/new-signups.csv
    if len(words) < 2:
        print("Usage: uv run mailroom import <signups file>")
        sys.exit(1)

    path = words[1]
    # A mistake that stops everything: one plain sentence, exit code 2.
    if not os.path.exists(path):
        print(f"There is no file called {path}.")
        sys.exit(2)

    content = read_subscribers(path)
    missing = missing_columns(content)
    if missing:
        print(f"{path} is missing these columns: {', '.join(missing)}.")
        sys.exit(2)

    run_date = get_run_date(words)
    report = check_signups(content, run_date)
    for signup in report.good:
        print(f"{signup.first_name} {signup.last_name}: accepted")
    for problem in report.problems:
        print(f"Line {problem.line}, {problem.field}: {problem.message}")

    if report.problems:
        sys.exit(1)  # exit code 1: some rows had problems
    sys.exit(0)


def run_send(words):
    # uv run mailroom send issues/issue-01.md --dry-run --run-date 2026-12-07
    if len(words) < 2:
        print("Usage: uv run mailroom send <issue file> --dry-run [--run-date YYYY-MM-DD]")
        sys.exit(1)

    # Real sending isn't built yet, so without --dry-run nothing happens.
    if "--dry-run" not in words:
        print("Real sending isn't built yet. Add --dry-run to write the plan.")
        sys.exit(2)

    path = words[1]
    if not os.path.exists(path):
        print(f"There is no file called {path}.")
        sys.exit(2)

    # Check the issue first: if it breaks a rule, no plan is written.
    issue = Issue(read_subscribers(path))
    problems = check_issue(issue)
    if problems:
        for problem in problems:
            print(problem)
        print("No plan written.")
        sys.exit(1)

    subscribers = parse_subscribers(read_subscribers(DATA_FILE))
    run_date = get_run_date(words)
    plan = build_send_plan(issue, subscribers, run_date)

    # Turn the plan into plain lists and dictionaries, so json can write it.
    entries = []
    for entry in plan.entries:
        entries.append({"to": entry.to, "subject": entry.subject, "text": entry.text})
    plan_data = {"run_date": plan.run_date.isoformat(), "entries": entries}

    os.makedirs(OUTBOX_FOLDER, exist_ok=True)  # make outbox/ if it isn't there yet
    with open(PLAN_FILE, "w") as f:
        f.write(json.dumps(plan_data, indent=2))
    print(f"Wrote {PLAN_FILE}: {len(entries)} emails for {plan.run_date}.")
    sys.exit(0)


def run_send_one(words):
    # uv run mailroom send-one issues/issue-01.md --to delivered@resend.dev
    to = get_option(words, "--to")
    if len(words) < 2 or not to:
        print("Usage: uv run mailroom send-one <issue file> --to <email address>")
        sys.exit(1)

    path = words[1]
    if not os.path.exists(path):
        print(f"There is no file called {path}.")
        sys.exit(2)

    issue = Issue(read_subscribers(path))
    problems = check_issue(issue)
    if problems:
        for problem in problems:
            print(problem)
        print("Nothing sent.")
        sys.exit(1)

    # The address and the key come from the environment, never from the code.
    address = os.environ.get("RESEND_API_URL", "http://localhost:4000").rstrip("/")
    key = os.environ.get("RESEND_API_KEY", "re_practice")

    # trust_env=False: ignore the computer's proxy settings, so a request to
    # localhost can't be passed on to another computer.
    client = httpx.Client(trust_env=False)
    email = plan_email(issue, to, "there")  # no name for a test address: "Hi there"
    # One random label for this email. Every try carries the same one, so the
    # server can tell a repeat from a new email.
    idempotency_key = str(uuid.uuid4())
    result = send_with_retries(client, time, address, key, email, idempotency_key)
    if result.status_code == 0:
        for problem in result.problems:
            print(problem)
        if result.maybe_sent:
            print("The email may have been sent. Check before sending it again.")
        else:
            print("Nothing sent.")
        sys.exit(2)

    print(f"Status code: {result.status_code}")
    if result.problems:
        for problem in result.problems:
            print(problem)
        if result.maybe_sent:
            print("The email may have been sent. Check before sending it again.")
        sys.exit(1)
    print(f"Id: {result.email_id}")

    found = get_status_with_retries(client, time, address, key, result.email_id)
    if found.problems:
        print("The email was sent, but the server didn't give it back.")
        for problem in found.problems:
            print(problem)
        sys.exit(1)
    print(f"Email status: {found.status}")
    sys.exit(0)


def main():
    words = sys.argv[1:]  # everything typed after the program name
    if len(words) > 0 and words[0] == "subscribers":
        show_subscribers(words)
    elif len(words) > 0 and words[0] == "next-send":
        show_next_send(words)
    elif len(words) > 0 and words[0] == "check":
        run_check(words)
    elif len(words) > 0 and words[0] == "import":
        run_import(words)
    elif len(words) > 0 and words[0] == "send":
        run_send(words)
    elif len(words) > 0 and words[0] == "send-one":
        run_send_one(words)
    else:
        print("Hello from mailroom-live!")


if __name__ == "__main__":
    main()
