import asyncio
import json
import os
import sys
import time
import uuid
from datetime import date, timedelta

import httpx
import resend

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
from mailroom.sending import build_send_plan, plan_email, make_label
from mailroom.delivery import REAL_ADDRESS, send_email, send_with_retries, get_status_with_retries, is_local_address
from mailroom.delivery_sdk import send_email_with_sdk
from mailroom.send_many import send_one_by_one, send_at_once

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


def get_server_address():
    return os.environ.get("RESEND_API_URL", "http://localhost:4000").rstrip("/")


def get_server_key():
    return os.environ.get("RESEND_API_KEY", "re_practice")


def get_real_settings():
    # For send-one --real. Both come from the terminal: a real key and a real
    # person's address must never be in the code or in git.
    key = os.environ.get("RESEND_API_KEY", "")
    approved = os.environ.get("RESEND_REAL_TO", "")
    if not key or key == "re_practice":
        print("--real needs your real key in RESEND_API_KEY.")
        sys.exit(2)
    if not approved:
        print("--real needs the one approved address in RESEND_REAL_TO.")
        sys.exit(2)
    return key, approved


def get_latency(words):
    # Seconds to wait before each request. 0 if --latency wasn't typed.
    if "--latency" not in words:
        return 0
    try:
        latency = float(get_option(words, "--latency"))
    except ValueError:
        latency = -1
    if not 0 <= latency <= 60:
        print("--latency must be a number of seconds from 0 to 60, e.g. 0.3.")
        sys.exit(2)
    return latency


def get_limit(words):
    # How many emails to send at once. 0 if --at-once wasn't typed.
    if "--at-once" not in words:
        return 0
    text = get_option(words, "--at-once")
    if not text.isdecimal() or int(text) == 0:
        print("--at-once must be a whole number, 1 or more, e.g. 5.")
        sys.exit(2)
    return int(text)


async def send_plan_at_once(address, key, emails, labels, latency, limit):
    async with httpx.AsyncClient(trust_env=False, timeout=5) as client:
        return await send_at_once(client, asyncio, address, key, emails, labels, latency, limit)


def send_plan(plan, issue_name, latency, limit, use_sdk):
    # Send every email of the plan, then print each result in the plan's order.
    address = get_server_address()
    key = get_server_key()
    if not is_local_address(address):
        print(f"Refused: {address} is not localhost.")
        print("Nothing sent.")
        sys.exit(2)

    labels = []
    for email in plan.entries:
        labels.append(make_label(plan.run_date, issue_name, email.to))

    start = time.perf_counter()  # a stopwatch: read it before and after
    if limit:
        results = asyncio.run(send_plan_at_once(address, key, plan.entries, labels, latency, limit))
        how = f"at most {limit} at once"
    elif use_sdk:
        sdk_client = resend.RequestsClient(timeout=5)
        results = send_one_by_one(sdk_client, time, address, key, plan.entries, labels, latency, send=send_email_with_sdk)
        how = "one by one with the SDK"
    else:
        with httpx.Client(trust_env=False, timeout=5) as client:
            results = send_one_by_one(client, time, address, key, plan.entries, labels, latency)
        how = "one by one"
    seconds = time.perf_counter() - start

    sent = 0
    for email, result in zip(plan.entries, results):
        if result.problems:
            print(f"{email.to}: FAILED, {' '.join(result.problems)}")
            if result.maybe_sent:
                print("  It may have been sent anyway.")
        else:
            print(f"{email.to}: sent, id {result.email_id}")
            sent = sent + 1
    print(f"Sent {sent} of {len(results)} emails, {how}, in {seconds:.1f} seconds.")
    if sent < len(results):
        sys.exit(1)
    sys.exit(0)


def run_send(words):
    # uv run mailroom send issues/issue-01.md --run-date 2026-12-07 --latency 0.3 --at-once 5
    # With --dry-run nothing is sent: the plan is only written to a file.
    if len(words) < 2:
        print("Usage: uv run mailroom send <issue file> [--dry-run] [--run-date YYYY-MM-DD]")
        print("       [--latency SECONDS] [--at-once HOW_MANY | --sdk]")
        sys.exit(1)

    if "--real" in words:
        print("--real works only with send-one, never with the whole list.")
        sys.exit(2)

    # Read the options first, so a typing mistake stops before anything is sent.
    latency = get_latency(words)
    limit = get_limit(words)
    use_sdk = "--sdk" in words
    if use_sdk and limit:
        print("--sdk sends one by one, so it can't be used with --at-once.")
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
        if "--dry-run" in words:
            print("No plan written.")
        else:
            print("Nothing sent.")
        sys.exit(1)

    subscribers = parse_subscribers(read_subscribers(DATA_FILE))
    run_date = get_run_date(words)
    plan = build_send_plan(issue, subscribers, run_date)

    if "--dry-run" not in words:
        send_plan(plan, os.path.basename(path), latency, limit, use_sdk)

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
        print("Usage: uv run mailroom send-one <issue file> --to <email address> [--sdk] [--real]")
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
    address = get_server_address()
    key = get_server_key()
    approved = ""  # "" means: practice server only
    if "--real" in words:
        address = REAL_ADDRESS
        key, approved = get_real_settings()

    # trust_env=False: ignore the computer's proxy settings, so a request to
    # localhost can't be passed on to another computer.
    client = httpx.Client(trust_env=False)
    email = plan_email(issue, to, "there")  # no name for a test address: "Hi there"
    # One random label for this email. Every try carries the same one, so the
    # server can tell a repeat from a new email.
    idempotency_key = str(uuid.uuid4())
    if "--sdk" in words:
        # The same send, made by Resend's own package. Its limit is normally 30 seconds.
        sdk_client = resend.RequestsClient(timeout=5)
        result = send_with_retries(sdk_client, time, address, key, email, idempotency_key, send=send_email_with_sdk, approved=approved)
    else:
        result = send_with_retries(client, time, address, key, email, idempotency_key, send=send_email, approved=approved)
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
    if approved:
        print("The real Resend accepted it. Check your inbox, and the spam folder too.")
        sys.exit(0)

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
