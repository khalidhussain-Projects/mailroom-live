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
        joined = parse_joined_on(columns[joined_column])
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
