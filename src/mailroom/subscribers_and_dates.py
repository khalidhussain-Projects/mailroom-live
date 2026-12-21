from dataclasses import dataclass
from datetime import date, timedelta

GROUPS = ["frequent-travellers", "students-abroad", "pilgrims-abroad"]


@dataclass
class Subscriber:
    first_name: str
    last_name: str
    email: str
    group: str
    joined_on: str  # kept as text -- some rows have a joined_on that can't be parsed
    consent: str


def parse_subscribers(content):
    # Turn the raw CSV text into a list of Subscriber objects, one per row.
    lines = content.strip().split("\n")
    header = lines[0].split(",")
    data_lines = lines[1:]  # drop the header row

    first_column = header.index("first_name")
    last_column = header.index("last_name")
    email_column = header.index("email")
    group_column = header.index("group")
    joined_column = header.index("joined_on")
    consent_column = header.index("consent")

    subscribers = []
    for line in data_lines:
        columns = line.split(",")
        subscribers.append(Subscriber(
            first_name=columns[first_column],
            last_name=columns[last_column],
            email=columns[email_column],
            group=columns[group_column],
            joined_on=columns[joined_column],
            consent=columns[consent_column],
        ))
    return subscribers


def count_emails(subscribers):
    return len(subscribers)


def count_group(subscribers, group_name):
    count = 0
    for subscriber in subscribers:
        if subscriber.group == group_name:
            count = count + 1
    return count


def days_in_month(year, month):
    # The last day of a month is the day before the 1st of the next month.
    if month == 12:
        first_of_next = date(year + 1, 1, 1)
    else:
        first_of_next = date(year, month + 1, 1)
    last_day = first_of_next - timedelta(days=1)
    return last_day.day


def is_valid_joined_on(text):
    # Check the text BEFORE turning it into a date, so bad data can't crash us.
    parts = text.split("/")

    # 1. Shape: exactly month/day/year
    if len(parts) != 3:
        return False

    # 2. Every part must be made only of digits
    for part in parts:
        if part.isdigit() == False:
            return False

    month = int(parts[0])
    day = int(parts[1])
    year = int(parts[2])

    # 3. A real calendar day
    if year < 1 or year > 9999:
        return False
    if month < 1 or month > 12:
        return False
    if day < 1 or day > days_in_month(year, month):
        return False
    return True


def find_bad_dates(subscribers):
    # Return a list like ["Jonas Berg: 2026-02-30"] for every row whose
    # joined_on can't be read. Returns [] when every date is fine.
    bad = []
    for subscriber in subscribers:
        if is_valid_joined_on(subscriber.joined_on) == False:
            bad.append(f"{subscriber.first_name} {subscriber.last_name}: {subscriber.joined_on}")
    return bad


def parse_joined_on(text):
    # The CSV writes dates as month/day/year, e.g. "10/21/2026".
    parts = text.split("/")
    month = int(parts[0])
    day = int(parts[1])
    year = int(parts[2])
    return date(year, month, day)


def count_joined_since(subscribers, run_date, days):
    # Count people who joined in the `days` days up to and including run_date.
    # run_date is passed in -- this function never reads today's date.
    start_date = run_date - timedelta(days=days)
    count = 0
    for subscriber in subscribers:
        if is_valid_joined_on(subscriber.joined_on) == False:
            continue  # skip bad rows; find_bad_dates() reports them
        joined = parse_joined_on(subscriber.joined_on)
        if joined >= start_date and joined <= run_date:
            count = count + 1
    return count


def next_send_date(run_date):
    # The next send is the first Monday of the month after run_date.
    if run_date.month == 12:
        day = date(run_date.year + 1, 1, 1)
    else:
        day = date(run_date.year, run_date.month + 1, 1)

    # weekday(): Monday is 0. Step forward one day until we hit a Monday.
    while day.weekday() != 0:
        day = day + timedelta(days=1)
    return day
