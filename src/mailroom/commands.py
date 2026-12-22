import os
import sys
from datetime import date, timedelta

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

DATA_FILE = "data/subscribers.csv"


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
    else:
        print("Hello from mailroom-live!")


if __name__ == "__main__":
    main()
