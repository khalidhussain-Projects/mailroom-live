from dataclasses import dataclass
from datetime import date

from mailroom.issue import check_issue

# What every issue's footer placeholders are filled with.
COMPANY_ADDRESS = "12 Leaf Lane, Portland, OR 97201"
UNSUBSCRIBE_URL = "https://tpllife.example/unsubscribe"


@dataclass
class PlannedEmail:
    to: str       # the subscriber's email address
    subject: str  # the issue's subject, placeholders filled in
    text: str     # the issue's body, placeholders filled in


@dataclass
class SendPlan:
    run_date: date  # passed in -- the plan never reads today's date
    entries: list   # one PlannedEmail per subscriber; [] if the issue fails the check


def fill_placeholders(text, first_name):
    # Swap every {{...}} placeholder for its real value.
    text = text.replace("{{first_name}}", first_name)
    text = text.replace("{{company_address}}", COMPANY_ADDRESS)
    text = text.replace("{{unsubscribe_url}}", UNSUBSCRIBE_URL)
    return text


def plan_email(issue, to, first_name):
    # One finished email: this issue, for this person.
    return PlannedEmail(
        to=to,
        subject=fill_placeholders(issue.subject, first_name),
        text=fill_placeholders(issue.body.strip(), first_name),
    )


def build_send_plan(issue, subscribers, run_date):
    # The issue is checked first: if any rule fails, nobody gets it.
    if check_issue(issue):
        return SendPlan(run_date, [])

    entries = []
    for subscriber in subscribers:
        entries.append(plan_email(issue, subscriber.email, subscriber.first_name))
    return SendPlan(run_date, entries)


def make_label(run_date, issue_name, to):
    # The label (Idempotency-Key) for one email of a plan. The same date, issue
    # and reader always give the same label, so running the same send twice
    # doesn't send anyone a second email.
    return f"{run_date.isoformat()}/{issue_name}/{to}"
