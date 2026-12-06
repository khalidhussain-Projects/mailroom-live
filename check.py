from datetime import date

from mailroom import count_joined_since, next_send_date, is_valid_joined_on, find_bad_dates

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


# ---- Bad-date checks: skip bad rows and report them (option A) ----

# A tiny made-up file: 2 good recent rows, 1 good old row, 2 bad rows.
SAMPLE = """first_name,last_name,email,group,joined_on,consent
Amara,Diallo,amara@example.com,students-abroad,10/21/2026,waitlist form
Kwame,Asante,kwame@example.com,students-abroad,11/19/2026,waitlist form
Ravi,Menon,ravi@example.com,pilgrims-abroad,7/19/2026,waitlist form
Jonas,Berg,jonas@example.com,pilgrims-abroad,2026-02-30,waitlist form
Mei,Lin,mei@example.com,pilgrims-abroad,2/30/2026,waitlist form
"""


def test_valid_dates_pass():
    assert is_valid_joined_on("10/15/2026") == True
    assert is_valid_joined_on("2/28/2026") == True
    assert is_valid_joined_on("12/31/2026") == True


def test_bad_dates_fail():
    assert is_valid_joined_on("2026-02-30") == False  # wrong shape (no /)
    assert is_valid_joined_on("") == False            # empty
    assert is_valid_joined_on("10/15") == False       # only 2 parts
    assert is_valid_joined_on("10/x/2026") == False   # not a number
    assert is_valid_joined_on("13/1/2026") == False   # no month 13
    assert is_valid_joined_on("2/30/2026") == False   # no Feb 30


def test_count_skips_bad_rows():
    # Amara and Kwame are in the window; Ravi is too old; Jonas and Mei are skipped.
    assert count_joined_since(SAMPLE, date(2026, 11, 20), 30) == 2


def test_find_bad_dates_lists_them():
    assert find_bad_dates(SAMPLE) == ["Jonas Berg: 2026-02-30", "Mei Lin: 2/30/2026"]


def test_real_file_has_no_bad_dates(file_content):
    assert find_bad_dates(file_content) == []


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
    test_valid_dates_pass()
    test_bad_dates_fail()
    test_count_skips_bad_rows()
    test_find_bad_dates_lists_them()
    test_real_file_has_no_bad_dates(content)

    print("All tests passed!")


if __name__ == "__main__":
    main()
