from datetime import date

from mailroom import count_joined_since, next_send_date

DATA_FILE = "data/subscribers.csv"


# ---- Tests, written first, before read_subscribers_file() exists below ----

def test_read_returns_string(file_content):
    assert type(file_content) == str


def test_total_emails(file_content):
    lines = file_content.strip().split("\n")
    data_lines = lines[1:]  # drop the header row
    assert len(data_lines) == 24


def test_frequent_travellers_group_count(file_content):
    lines = file_content.strip().split("\n")
    data_lines = lines[1:]  # drop the header row

    count = 0
    for line in data_lines:
        if "frequent-travellers" in line:
            count = count + 1

    assert count == 8


# ---- Date checks: the run date is passed in, never read from the clock ----

def test_joined_in_last_30_days(file_content):
    run_date = date(2026, 11, 20)
    # 7 people joined from 2026-10-21 up to 2026-11-20
    assert count_joined_since(file_content, run_date, 30) == 7


def test_joined_exactly_30_days_ago_counts(file_content):
    # Amara Diallo joined on 2026-10-21, exactly 30 days before 2026-11-20.
    # With a 30-day window she counts (7); with 29 days she drops out (6).
    run_date = date(2026, 11, 20)
    assert count_joined_since(file_content, run_date, 30) == 7
    assert count_joined_since(file_content, run_date, 29) == 6


def test_next_send_from_november():
    assert next_send_date(date(2026, 11, 20)) == date(2026, 12, 7)


def test_next_send_from_december():
    assert next_send_date(date(2026, 12, 7)) == date(2027, 1, 4)


# ---- The actual code, written to satisfy the tests above ----

def read_subscribers_file(path):
    with open(path) as f:
        content = f.read()
    return content


# ---- Run everything ----

def main():
    content = read_subscribers_file(DATA_FILE)

    test_read_returns_string(content)
    test_total_emails(content)
    test_frequent_travellers_group_count(content)
    test_joined_in_last_30_days(content)
    test_joined_exactly_30_days_ago_counts(content)
    test_next_send_from_november()
    test_next_send_from_december()

    print("All tests passed!")


if __name__ == "__main__":
    main()
