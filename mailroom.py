from datetime import date, timedelta


def read_subscribers(path):
    with open(path) as f:
        content = f.read()
    return content


def count_emails(content):
    lines = content.strip().split("\n")
    data_lines = lines[1:]  # drop the header row
    return len(data_lines)


def count_group(content, group_name):
    lines = content.strip().split("\n")
    data_lines = lines[1:]  # drop the header row

    count = 0
    for line in data_lines:
        if group_name in line:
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


def find_bad_dates(content):
    # Return a list like ["Jonas Berg: 2026-02-30"] for every row whose
    # joined_on can't be read. Returns [] when every date is fine.
    lines = content.strip().split("\n")
    header = lines[0].split(",")
    first_column = header.index("first_name")
    last_column = header.index("last_name")
    joined_column = header.index("joined_on")
    data_lines = lines[1:]  # drop the header row

    bad = []
    for line in data_lines:
        columns = line.split(",")
        text = columns[joined_column]
        if is_valid_joined_on(text) == False:
            bad.append(f"{columns[first_column]} {columns[last_column]}: {text}")
    return bad


def parse_joined_on(text):
    # The CSV writes dates as month/day/year, e.g. "10/21/2026".
    parts = text.split("/")
    month = int(parts[0])
    day = int(parts[1])
    year = int(parts[2])
    return date(year, month, day)


def count_joined_since(content, run_date, days):
    # Count people who joined in the `days` days up to and including run_date.
    # run_date is passed in -- this function never reads today's date.
    lines = content.strip().split("\n")
    header = lines[0].split(",")
    joined_column = header.index("joined_on")
    data_lines = lines[1:]  # drop the header row

    start_date = run_date - timedelta(days=days)
    count = 0
    for line in data_lines:
        columns = line.split(",")
        text = columns[joined_column]
        if is_valid_joined_on(text) == False:
            continue  # skip bad rows; find_bad_dates() reports them
        joined = parse_joined_on(text)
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


def check_subject(issue_text):
    # Rule 1 in docs/email-rules.md: the file must START with a Subject line,
    # and the subject text (after "Subject:") must be 50 characters or fewer.
    # Returns a list of problems; an empty list means the subject is fine.
    lines = issue_text.split("\n")
    first_line = lines[0]

    if first_line[:8] != "Subject:":
        return ["Subject must be the first line"]

    subject = first_line[8:].strip()  # the words after "Subject:", no outer spaces
    if subject == "":
        return ["Subject is empty"]
    if len(subject) > 50:
        return [f"Subject is too long: {len(subject)} characters (max 50)"]
    return []
