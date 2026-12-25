
import asyncio
import json
from datetime import date

import httpx

from mailroom.commands import read_subscribers, get_run_date
from mailroom.subscribers_and_dates import (
    parse_subscribers,
    count_emails,
    count_group,
    count_joined_since,
    next_send_date,
    is_valid_joined_on,
    find_bad_dates,
)
from mailroom.checks import check_subject
from mailroom.issue import Issue, check_issue
from mailroom.signups import import_signups, is_future_joining_date, check_signups, missing_columns
from mailroom.sending import build_send_plan, plan_email, PlannedEmail, make_label
from mailroom.delivery_sdk import send_email_with_sdk
from mailroom.send_many import send_one_by_one, send_at_once
from mailroom.delivery import (
    send_email,
    get_email_status,
    is_local_address,
    is_safe_recipient,
    find_refusals,
    send_with_retries,
    get_status_with_retries,
)

DATA_FILE = "data/subscribers.csv"
SIGNUPS_FILE = "data/new-signups.csv"


# ---- Reading and counting the real subscriber file ----

def test_reading_the_file_gives_text():
    content = read_subscribers(DATA_FILE)
    assert type(content) == str


def test_file_has_24_subscribers():
    content = read_subscribers(DATA_FILE)
    subscribers = parse_subscribers(content)
    assert count_emails(subscribers) == 24


def test_frequent_travellers_group_has_8_people():
    content = read_subscribers(DATA_FILE)
    subscribers = parse_subscribers(content)
    assert count_group(subscribers, "frequent-travellers") == 8


def test_real_file_has_no_bad_dates():
    content = read_subscribers(DATA_FILE)
    subscribers = parse_subscribers(content)
    assert find_bad_dates(subscribers) == []


# ---- Date checks: the run date is passed in, never read from the clock ----

def test_30_days_before_nov_20_counts_7_people():
    # 7 people joined from 2026-10-21 up to 2026-11-20.
    # That includes Amara Diallo, who joined exactly 30 days before.
    content = read_subscribers(DATA_FILE)
    subscribers = parse_subscribers(content)
    assert count_joined_since(subscribers, date(2026, 11, 20), 30) == 7


def test_29_day_window_leaves_out_someone_who_joined_30_days_ago():
    # Same run date, one day shorter: Amara Diallo drops out.
    content = read_subscribers(DATA_FILE)
    subscribers = parse_subscribers(content)
    assert count_joined_since(subscribers, date(2026, 11, 20), 29) == 6


def test_30_days_before_nov_20_as_text_counts_7_people():
    # Same as test_30_days_before_nov_20_counts_7_people, but the run date
    # starts as the TEXT "2026-11-20", as typed on the command line.
    # get_run_date (commands.py) turns it into a real date, the same path as:
    #   uv run mailroom subscribers --since-days 30 --run-date 2026-11-20
    # The counter itself only takes real dates (the learner's decision).
    content = read_subscribers(DATA_FILE)
    subscribers = parse_subscribers(content)
    run_date = get_run_date(["subscribers", "--run-date", "2026-11-20"])
    assert count_joined_since(subscribers, run_date, 30) == 7


def test_next_send_after_nov_20_is_first_monday_of_december():
    assert next_send_date(date(2026, 11, 20)) == date(2026, 12, 7)


def test_next_send_after_december_is_first_monday_of_next_year():
    assert next_send_date(date(2026, 12, 7)) == date(2027, 1, 4)


# ---- Telling good joined_on dates from bad ones ----

def test_ordinary_date_is_accepted():
    assert is_valid_joined_on("10/15/2026") == True


def test_last_day_of_february_is_accepted():
    assert is_valid_joined_on("2/28/2026") == True


def test_last_day_of_the_year_is_accepted():
    assert is_valid_joined_on("12/31/2026") == True


def test_year_first_date_is_rejected():
    assert is_valid_joined_on("2026-02-30") == False


def test_empty_date_is_rejected():
    assert is_valid_joined_on("") == False


def test_date_without_a_year_is_rejected():
    assert is_valid_joined_on("10/15") == False


def test_date_with_letters_is_rejected():
    assert is_valid_joined_on("10/x/2026") == False


def test_month_13_is_rejected():
    assert is_valid_joined_on("13/1/2026") == False


def test_february_30_is_rejected():
    assert is_valid_joined_on("2/30/2026") == False


# ---- Bad rows: skip them when counting, and report them ----

# A tiny made-up file: 2 good recent rows, 1 good old row, 2 bad rows.
SAMPLE = """first_name,last_name,email,group,joined_on,consent
Amara,Diallo,amara@example.com,students-abroad,10/21/2026,waitlist form
Kwame,Asante,kwame@example.com,students-abroad,11/19/2026,waitlist form
Ravi,Menon,ravi@example.com,pilgrims-abroad,7/19/2026,waitlist form
Jonas,Berg,jonas@example.com,pilgrims-abroad,2026-02-30,waitlist form
Mei,Lin,mei@example.com,pilgrims-abroad,2/30/2026,waitlist form
"""


def test_counting_skips_rows_with_bad_dates():
    # Amara and Kwame are in the window; Ravi is too old; Jonas and Mei are skipped.
    subscribers = parse_subscribers(SAMPLE)
    assert count_joined_since(subscribers, date(2026, 11, 20), 30) == 2


def test_bad_dates_are_listed_with_the_person_name():
    subscribers = parse_subscribers(SAMPLE)
    assert find_bad_dates(subscribers) == ["Jonas Berg: 2026-02-30", "Mei Lin: 2/30/2026"]


# ---- Checking the Subject line of an issue (rule 1 in docs/email-rules.md) ----
# check_subject() gives back a list of problems; an empty list means the subject is fine.

def test_short_subject_has_no_problems():
    issue = Issue("Subject: The TPL Life Travelers club opens Monday\nPreview: Frequent travelers, your first TPL Life ticket is on us.")
    assert check_subject(issue) == []


def test_subject_of_exactly_50_characters_has_no_problems():
    issue = Issue("Subject: Your TPL Life Travelers pass arrives on Monday now\nPreview: Frequent travelers, your first TPL Life ticket is on us.")
    assert check_subject(issue) == []


def test_subject_of_51_characters_is_too_long():
    issue = Issue("Subject: Your TPL Life Travelers pass arrives on Monday now.\nPreview: Frequent travelers, your first TPL Life ticket is on us.")
    problems = check_subject(issue)
    assert len(problems) == 1
    assert "too long" in problems[0]


def test_empty_subject_is_a_problem():
    issue = Issue("Subject: \nPreview: Frequent travelers, your first TPL Life ticket is on us.")
    problems = check_subject(issue)
    assert len(problems) == 1
    assert "empty" in problems[0]


def test_subject_of_only_spaces_is_empty():
    issue = Issue("Subject:      \nPreview: Frequent travelers, your first TPL Life ticket is on us.")
    problems = check_subject(issue)
    assert len(problems) == 1
    assert "empty" in problems[0]


def test_no_subject_line_is_a_problem():
    issue = Issue("Preview: Frequent travelers, your first TPL Life ticket is on us.\n\nHi {{first_name}},")
    assert check_subject(issue) == ["Subject must be the first line"]


def test_subject_not_on_the_first_line_is_a_problem():
    issue = Issue("Hi {{first_name}},\n\nSubject: The TPL Life Travelers club opens Monday\nPreview: Frequent travelers, your first TPL Life ticket is on us.")
    assert check_subject(issue) == ["Subject must be the first line"]


def test_lowercase_subject_is_a_problem():
    # The learner's decision: it must be written exactly "Subject:" with a capital S.
    issue = Issue("subject: The TPL Life Travelers club opens Monday\nPreview: Frequent travelers, your first TPL Life ticket is on us.")
    assert check_subject(issue) == ["Subject must be the first line"]


def test_skin_tone_emoji_counts_as_two_characters():
    # The learner's decision: length is what Python's len() counts.
    # 👍🏽 is a thumbs-up plus a skin-tone patch, so len() counts it as 2.
    # A reader sees 50 characters here, but len() counts 51, so it's too long.
    issue = Issue("Subject: 👍🏽 Your TPL Life Travelers pass arrives Monday now!\nPreview: Frequent travelers, your first TPL Life ticket is on us.")
    problems = check_subject(issue)
    assert len(problems) == 1
    assert "51 characters" in problems[0]


# ---- The Issue object itself: subject, preview, body, links, personalize ----

def test_issue_01_has_one_link():
    text = read_subscribers("issues/issue-01.md")
    issue = Issue(text)
    assert issue.links == ["https://tpllife.example/travelers-club"]


def test_personalize_fills_in_first_name_and_keeps_unsubscribe_url():
    text = read_subscribers("issues/issue-01.md")
    issue = Issue(text)
    personalized = issue.personalize("Ayesha")
    assert "Hi Ayesha," in personalized
    assert "{{unsubscribe_url}}" in personalized


# ---- Checking a whole issue against docs/email-rules.md ----
# check_issue() gives back a list of every problem; an empty list means the issue is fine.
# Each made-up issue below is the same short issue with ONE thing changed (two for the last).

def test_real_issue_01_has_no_problems():
    text = read_subscribers("issues/issue-01.md")
    issue = Issue(text)
    assert check_issue(issue) == []


def test_preview_of_91_characters_is_one_problem():
    issue = Issue("""Subject: The TPL Life Travelers club opens Monday
Preview: Frequent travelers, your first TPL Life ticket is on us. Hand-picked by our travel experts.

Hi {{first_name}},

[Join The TPL Life Travelers Club](https://tpllife.example/travelers-club)

Travel well,
The TPL Life Travelers team

You're getting this because you joined the Globewell Travelers waitlist.
TPL Life, {{company_address}} · Unsubscribe: {{unsubscribe_url}}""")
    problems = check_issue(issue)
    assert len(problems) == 1
    assert "Preview" in problems[0]


def test_no_first_name_greeting_is_one_problem():
    issue = Issue("""Subject: The TPL Life Travelers club opens Monday
Preview: Frequent travelers, your first TPL Life ticket is on us.

Hi there,

[Join The TPL Life Travelers Club](https://tpllife.example/travelers-club)

Travel well,
The TPL Life Travelers team

You're getting this because you joined the Globewell Travelers waitlist.
TPL Life, {{company_address}} · Unsubscribe: {{unsubscribe_url}}""")
    problems = check_issue(issue)
    assert len(problems) == 1
    assert "first_name" in problems[0]


def test_two_links_is_one_problem_even_if_one_is_http():
    issue = Issue("""Subject: The TPL Life Travelers club opens Monday
Preview: Frequent travelers, your first TPL Life ticket is on us.

Hi {{first_name}},

[Join The TPL Life Travelers Club](https://tpllife.example/travelers-club)
[See the flights](http://tpllife.example/flights)

Travel well,
The TPL Life Travelers team

You're getting this because you joined the Globewell Travelers waitlist.
TPL Life, {{company_address}} · Unsubscribe: {{unsubscribe_url}}""")
    problems = check_issue(issue)
    assert len(problems) == 1
    assert "link" in problems[0]


def test_only_link_starting_http_is_one_problem():
    # The learner's decision: the one main link must start https://
    issue = Issue("""Subject: The TPL Life Travelers club opens Monday
Preview: Frequent travelers, your first TPL Life ticket is on us.

Hi {{first_name}},

[Join The TPL Life Travelers Club](http://tpllife.example/travelers-club)

Travel well,
The TPL Life Travelers team

You're getting this because you joined the Globewell Travelers waitlist.
TPL Life, {{company_address}} · Unsubscribe: {{unsubscribe_url}}""")
    problems = check_issue(issue)
    assert len(problems) == 1
    assert "https://" in problems[0]


def test_no_footer_and_no_greeting_is_two_problems():
    issue = Issue("""Subject: The TPL Life Travelers club opens Monday
Preview: Frequent travelers, your first TPL Life ticket is on us.

Hello traveler,

[Join The TPL Life Travelers Club](https://tpllife.example/travelers-club)

Travel well,
The TPL Life Travelers team""")
    assert len(check_issue(issue)) == 2


# ---- Rule 5: a sign-off before the footer ----
# The learner's decision (option B): the two text lines just above the footer
# (blank lines skipped) must be a closing line ending in a comma, then a sender line.
# issue-01 having no problems is already checked above.

def test_link_straight_before_footer_is_one_problem():
    issue = Issue("""Subject: The TPL Life Travelers club opens Monday
Preview: Frequent travelers, your first TPL Life ticket is on us.

Hi {{first_name}},

[Join The TPL Life Travelers Club](https://tpllife.example/travelers-club)

You're getting this because you joined the Globewell Travelers waitlist.
TPL Life, {{company_address}} · Unsubscribe: {{unsubscribe_url}}""")
    problems = check_issue(issue)
    assert len(problems) == 1
    assert "sign-off" in problems[0]


def test_closing_line_without_a_comma_is_one_problem():
    issue = Issue("""Subject: The TPL Life Travelers club opens Monday
Preview: Frequent travelers, your first TPL Life ticket is on us.

Hi {{first_name}},

[Join The TPL Life Travelers Club](https://tpllife.example/travelers-club)

Travel well
The TPL Life Travelers team

You're getting this because you joined the Globewell Travelers waitlist.
TPL Life, {{company_address}} · Unsubscribe: {{unsubscribe_url}}""")
    problems = check_issue(issue)
    assert len(problems) == 1
    assert "sign-off" in problems[0]


def test_closing_line_with_no_sender_line_is_one_problem():
    issue = Issue("""Subject: The TPL Life Travelers club opens Monday
Preview: Frequent travelers, your first TPL Life ticket is on us.

Hi {{first_name}},

[Join The TPL Life Travelers Club](https://tpllife.example/travelers-club)

Travel well,

You're getting this because you joined the Globewell Travelers waitlist.
TPL Life, {{company_address}} · Unsubscribe: {{unsubscribe_url}}""")
    problems = check_issue(issue)
    assert len(problems) == 1
    assert "sign-off" in problems[0]


# ---- Footer present but not written exactly (the learner's option B) ----

def test_curly_apostrophe_in_footer_names_the_exact_start():
    # "You’re" with a curly apostrophe, as Word or Google Docs might type it.
    issue = Issue("""Subject: The TPL Life Travelers club opens Monday
Preview: Frequent travelers, your first TPL Life ticket is on us.

Hi {{first_name}},

[Join The TPL Life Travelers Club](https://tpllife.example/travelers-club)

Travel well,
The TPL Life Travelers team

You’re getting this because you joined the Globewell Travelers waitlist.
TPL Life, {{company_address}} · Unsubscribe: {{unsubscribe_url}}""")
    problems = check_issue(issue)
    assert len(problems) == 1
    assert "start exactly with" in problems[0]


# ---- Importing new signups: every row goes through the Subscriber model ----
# The learner's predictions for data/new-signups.csv:
#   accepted: Maria, Ines
#   rejected: Omar, Lena, Kofi, Hana, Tom (the learner decided a
#   joining date in the future is rejected), and Sara (the learner decided
#   the email domain must be example.com)

def signup_result_for(first_name):
    # Import the real signups file and return the result for one person.
    # The run date is passed in -- the import never reads today's date.
    content = read_subscribers(SIGNUPS_FILE)
    for result in import_signups(content, date(2026, 12, 21)):
        if result.first_name == first_name:
            return result
    raise AssertionError(f"{first_name} is not in {SIGNUPS_FILE}")


def test_maria_with_every_field_filled_in_is_accepted():
    assert signup_result_for("Maria").accepted == True


def test_sara_with_a_gmail_address_is_rejected():
    assert signup_result_for("Sara").accepted == False


def test_tom_who_joins_in_january_2027_is_rejected():
    # The run date is 2026-12-21, so 2027-01-15 is in the future.
    assert signup_result_for("Tom").accepted == False


def test_ines_with_every_field_filled_in_is_accepted():
    assert signup_result_for("Ines").accepted == True


def test_omar_with_no_email_is_rejected():
    assert signup_result_for("Omar").accepted == False


def test_lena_with_empty_consent_is_rejected():
    assert signup_result_for("Lena").accepted == False


def test_kofi_with_group_frequent_travellers_in_capitals_is_rejected():
    assert signup_result_for("Kofi").accepted == False


def test_hana_with_date_written_day_month_year_is_rejected():
    assert signup_result_for("Hana").accepted == False


# ---- What counts as an email address (the learner's rule: an @ and a dot) ----

def email_is_accepted(email):
    # Import one made-up row where everything but the email is fine.
    content = "first_name,last_name,email,group,joined_on,consent\n"
    content = content + "Ayla,Demir," + email + ",students-abroad,2026-11-10,waitlist form\n"
    return import_signups(content, date(2026, 12, 21))[0].accepted


def test_normal_email_is_accepted():
    assert email_is_accepted("maria.lopez@example.com") == True


def test_email_with_no_dot_after_the_at_is_rejected():
    assert email_is_accepted("maria.lopez@example") == False


def test_email_with_no_at_is_rejected():
    assert email_is_accepted("maria.lopez.example.com") == False


def test_email_with_a_space_at_the_start_is_rejected():
    assert email_is_accepted(" maria.lopez@example.com") == False


def test_email_with_a_different_domain_is_rejected():
    assert email_is_accepted("maria.lopez@gmail.com") == False


# ---- Telling a future joining date from one that isn't (the model can't do
# this check itself -- see AGENTS.md) ----

def test_a_joining_date_after_the_run_date_is_a_future_date():
    assert is_future_joining_date(date(2027, 1, 15), date(2026, 12, 21)) == True


def test_a_joining_date_on_the_run_date_is_not_a_future_date():
    assert is_future_joining_date(date(2026, 12, 21), date(2026, 12, 21)) == False


def test_a_joining_date_before_the_run_date_is_not_a_future_date():
    assert is_future_joining_date(date(2026, 11, 1), date(2026, 12, 21)) == False


# ---- Empty names and consent (the learner's rule: only spaces counts as empty) ----

def row_is_accepted(first_name, last_name, consent):
    # Import one made-up row where everything but the names and consent is fine.
    content = "first_name,last_name,email,group,joined_on,consent\n"
    content = content + first_name + "," + last_name + ",ayla.demir@example.com,students-abroad,2026-11-10," + consent + "\n"
    return import_signups(content, date(2026, 12, 21))[0].accepted


def test_empty_first_name_is_rejected():
    assert row_is_accepted("", "Demir", "waitlist form") == False


def test_empty_last_name_is_rejected():
    assert row_is_accepted("Ayla", "", "waitlist form") == False


def test_first_name_of_only_spaces_is_rejected():
    assert row_is_accepted("   ", "Demir", "waitlist form") == False


def test_last_name_of_only_spaces_is_rejected():
    assert row_is_accepted("Ayla", "   ", "waitlist form") == False


def test_consent_of_only_spaces_is_rejected():
    assert row_is_accepted("Ayla", "Demir", "   ") == False


# ---- Bad data is a report, not a crash: the good ones plus every problem,
# each with its line in the file and its field ----

def signup_report():
    content = read_subscribers(SIGNUPS_FILE)
    return check_signups(content, date(2026, 12, 21))


def problem_for_line(line):
    # The first problem reported on one line of the file.
    for problem in signup_report().problems:
        if problem.line == line:
            return problem
    raise AssertionError(f"no problem was reported on line {line}")


def test_new_signups_file_gives_2_good_subscribers():
    good = signup_report().good
    assert len(good) == 2
    assert good[0].first_name == "Maria"
    assert good[1].first_name == "Ines"


def test_new_signups_file_gives_6_problems():
    assert len(signup_report().problems) == 6


def test_omar_problem_is_line_3_email():
    assert problem_for_line(3).field == "email"


def test_lena_problem_is_line_4_consent():
    assert problem_for_line(4).field == "consent"


def test_kofi_problem_is_line_5_group():
    assert problem_for_line(5).field == "group"


def test_hana_problem_is_line_6_joined_on():
    assert problem_for_line(6).field == "joined_on"


def test_sara_problem_is_line_7_email():
    assert problem_for_line(7).field == "email"


def test_tom_problem_is_line_8_joined_on():
    assert problem_for_line(8).field == "joined_on"


def test_a_row_with_two_things_wrong_gives_two_problems_on_the_same_line():
    content = "first_name,last_name,email,group,joined_on,consent\n"
    content = content + "Ayla,Demir,ayla.demir.example.com,students-abroad,2026-11-10,\n"
    problems = check_signups(content, date(2026, 12, 21)).problems
    assert len(problems) == 2
    assert problems[0].line == 2
    assert problems[1].line == 2


def test_a_file_without_an_email_column_is_missing_email():
    content = "first_name,last_name,group,joined_on,consent\n"
    content = content + "Ayla,Demir,students-abroad,2026-11-10,waitlist form\n"
    assert missing_columns(content) == ["email"]


def test_import_lists_every_reason_for_a_row_with_two_things_wrong():
    # The learner's decision: a rejected row keeps a list of every reason,
    # not just the first one.
    content = "first_name,last_name,email,group,joined_on,consent\n"
    content = content + "Ayla,Demir,ayla.demir.example.com,students-abroad,2026-11-10,\n"
    result = import_signups(content, date(2026, 12, 21))[0]
    assert result.reasons == ["email must contain @", "consent must not be empty"]


# ---- The send plan (mailroom send <issue> --dry-run) ----

def send_plan_for(issue_text):
    # Build the plan for the real subscribers, on the run date 2026-12-07.
    subscribers = parse_subscribers(read_subscribers(DATA_FILE))
    return build_send_plan(Issue(issue_text), subscribers, date(2026, 12, 7))


def test_send_plan_has_one_entry_for_each_of_the_24_subscribers():
    plan = send_plan_for(read_subscribers("issues/issue-01.md"))
    assert len(plan.entries) == 24


def test_first_send_plan_entry_goes_to_ayesha_khan():
    plan = send_plan_for(read_subscribers("issues/issue-01.md"))
    assert plan.entries[0].to == "ayesha.khan@example.com"


def test_first_send_plan_entry_says_hi_ayesha():
    plan = send_plan_for(read_subscribers("issues/issue-01.md"))
    assert "Hi Ayesha" in plan.entries[0].text


def test_an_issue_that_fails_the_check_gets_no_send_plan_entries():
    # No "Subject:" line, so the check fails.
    plan = send_plan_for("Hi {{first_name}},\nThis issue has no subject line.")
    assert plan.entries == []


# ---- Sending one email (mailroom send-one <issue> --to <address>) ----
# No test needs the real server: FakeServer stands in for it. It remembers
# what it was sent, and always gives back the reply it was made with.

LOCAL = "http://localhost:4000"


class FakeReply:
    def __init__(self, status_code, data):
        self.status_code = status_code
        self.data = data
        self.text = str(data)
        self.headers = {}

    def json(self):
        return self.data


class FakeServer:
    def __init__(self, status_code, data):
        self.reply = FakeReply(status_code, data)
        self.requests = []

    def post(self, url, headers, json):
        self.requests.append({"url": url, "headers": headers, "json": json})
        return self.reply

    def get(self, url, headers):
        self.requests.append({"url": url, "headers": headers})
        return self.reply


def issue_01_email(to):
    return plan_email(Issue(read_subscribers("issues/issue-01.md")), to, "there")


def test_localhost_with_a_port_is_a_local_address():
    assert is_local_address("http://localhost:4000") == True


def test_the_real_resend_address_is_not_local():
    assert is_local_address("https://api.resend.com") == False


def test_a_website_name_starting_with_localhost_is_not_local():
    assert is_local_address("http://localhost.evil.com") == False


def test_localhost_used_as_a_login_name_is_not_local():
    assert is_local_address("http://localhost:4000@evil.com") == False


def test_example_com_recipient_is_safe():
    assert is_safe_recipient("maria.lopez@example.com") == True


def test_resend_dev_recipient_is_safe():
    assert is_safe_recipient("delivered@resend.dev") == True


def test_gmail_recipient_is_not_safe():
    assert is_safe_recipient("maria.lopez@gmail.com") == False


def test_recipient_at_a_lookalike_domain_is_not_safe():
    assert is_safe_recipient("maria.lopez@notexample.com") == False


def test_second_recipient_hidden_behind_a_comma_is_not_safe():
    assert is_safe_recipient("maria@gmail.com,delivered@resend.dev") == False


def test_nothing_is_sent_when_the_address_is_not_localhost():
    server = FakeServer(200, {"id": "abc"})
    result = send_email(server, "https://api.resend.com", "re_practice", issue_01_email("delivered@resend.dev"))
    assert server.requests == []
    assert len(result.problems) == 1


def test_nothing_is_sent_when_the_recipient_is_not_safe():
    server = FakeServer(200, {"id": "abc"})
    result = send_email(server, LOCAL, "re_practice", issue_01_email("maria.lopez@gmail.com"))
    assert server.requests == []
    assert len(result.problems) == 1


def test_a_good_email_gives_back_200_and_the_id():
    server = FakeServer(200, {"id": "abc"})
    result = send_email(server, LOCAL, "re_practice", issue_01_email("delivered@resend.dev"))
    assert result.status_code == 200
    assert result.email_id == "abc"


def test_the_email_is_posted_to_emails_with_the_key_as_a_bearer_header():
    server = FakeServer(200, {"id": "abc"})
    send_email(server, LOCAL, "re_practice", issue_01_email("delivered@resend.dev"))
    assert server.requests[0]["url"] == "http://localhost:4000/emails"
    assert server.requests[0]["headers"] == {"Authorization": "Bearer re_practice"}


def test_the_posted_email_has_from_to_subject_and_text():
    server = FakeServer(200, {"id": "abc"})
    email = issue_01_email("delivered@resend.dev")
    send_email(server, LOCAL, "re_practice", email)
    assert server.requests[0]["json"] == {
        "from": "onboarding@resend.dev",
        "to": ["delivered@resend.dev"],
        "subject": "The TPL Life Travelers club opens Monday",
        "text": email.text,
    }


def test_an_email_the_server_rejects_has_a_problem_and_no_id():
    server = FakeServer(422, {"message": "bad email"})
    result = send_email(server, LOCAL, "re_practice", issue_01_email("delivered@resend.dev"))
    assert result.status_code == 422
    assert result.email_id == ""
    assert len(result.problems) == 1


def test_getting_the_email_back_gives_its_status():
    server = FakeServer(200, {"id": "abc", "status": "delivered"})
    assert get_email_status(server, LOCAL, "re_practice", "abc").status == "delivered"
    assert server.requests[0]["url"] == "http://localhost:4000/emails/abc"


def test_an_unknown_id_is_reported_as_404_email_not_found():
    server = FakeServer(404, {"message": "Email not found"})
    result = get_email_status(server, LOCAL, "re_practice", "does-not-exist")
    assert result.problems == ["404: Email not found"]


def test_an_unknown_id_is_asked_for_only_once():
    server = FakeServer(404, {"message": "Email not found"})
    get_email_status(server, LOCAL, "re_practice", "does-not-exist")
    assert len(server.requests) == 1


class BrokenServer:
    # Stands in for a server that never answers: every request raises an error.
    def __init__(self, error):
        self.error = error

    def post(self, url, headers, json):
        raise self.error

    def get(self, url, headers):
        raise self.error


def test_sending_when_nobody_answers_is_reported_in_one_sentence():
    server = BrokenServer(httpx.ConnectError("Connection refused"))
    result = send_email(server, LOCAL, "re_practice", issue_01_email("delivered@resend.dev"))
    assert result.problems == ["Nobody answered at http://localhost:4000. Is the server running?"]


def test_an_email_was_not_sent_when_nobody_answers():
    server = BrokenServer(httpx.ConnectError("Connection refused"))
    result = send_email(server, LOCAL, "re_practice", issue_01_email("delivered@resend.dev"))
    assert result.maybe_sent == False


def test_an_email_may_have_been_sent_when_the_answer_is_lost():
    server = BrokenServer(httpx.ReadTimeout("timed out"))
    result = send_email(server, LOCAL, "re_practice", issue_01_email("delivered@resend.dev"))
    assert result.maybe_sent == True


def test_asking_for_a_status_when_nobody_answers_is_reported_in_one_sentence():
    server = BrokenServer(httpx.ConnectError("Connection refused"))
    result = get_email_status(server, LOCAL, "re_practice", "abc")
    assert result.problems == ["Nobody answered at http://localhost:4000. Is the server running?"]


class FakeClock:
    # Stands in for the time module: writes down each wait instead of waiting.
    def __init__(self):
        self.waits = []

    def sleep(self, seconds):
        self.waits.append(seconds)


class ChangingServer:
    # Gives a different reply each time. None means nobody answers that time.
    def __init__(self, replies):
        self.replies = replies
        self.requests = []

    def next_reply(self):
        reply = self.replies[len(self.requests) - 1]
        if reply is None:
            raise httpx.ConnectError("Connection refused")
        return reply

    def post(self, url, headers, json):
        self.requests.append({"url": url, "headers": headers, "json": json})
        return self.next_reply()

    def get(self, url, headers):
        self.requests.append({"url": url, "headers": headers})
        return self.next_reply()


def too_many_requests(seconds):
    reply = FakeReply(429, {"message": "Too many requests"})
    reply.headers = {"Retry-After": seconds}
    return reply


def send_issue_01(server, clock):
    email = issue_01_email("delivered@resend.dev")
    return send_with_retries(server, clock, LOCAL, "re_practice", email, "label-1")


def test_a_422_is_never_sent_again():
    server = ChangingServer([FakeReply(422, {"message": "no subject"})])
    result = send_issue_01(server, FakeClock())
    assert len(server.requests) == 1
    assert result.status_code == 422


def test_a_500_is_tried_again_and_can_then_work():
    server = ChangingServer([FakeReply(500, {}), FakeReply(200, {"id": "abc"})])
    result = send_issue_01(server, FakeClock())
    assert result.email_id == "abc"


def test_sending_is_tried_again_when_nobody_answers():
    server = ChangingServer([None, FakeReply(200, {"id": "abc"})])
    result = send_issue_01(server, FakeClock())
    assert result.email_id == "abc"


def test_sending_stops_after_3_tries():
    server = ChangingServer([None, None, None, FakeReply(200, {"id": "abc"})])
    result = send_issue_01(server, FakeClock())
    assert len(server.requests) == 3
    assert result.email_id == ""


def test_each_wait_is_longer_than_the_one_before():
    clock = FakeClock()
    send_issue_01(ChangingServer([None, None, None]), clock)
    assert clock.waits == [1, 2]


def test_a_429_waits_as_long_as_the_server_says():
    clock = FakeClock()
    server = ChangingServer([too_many_requests("7"), FakeReply(200, {"id": "abc"})])
    result = send_issue_01(server, clock)
    assert clock.waits == [7]
    assert result.email_id == "abc"


def test_a_429_asking_for_more_than_a_minute_is_not_waited_for():
    clock = FakeClock()
    server = ChangingServer([too_many_requests("3600")])
    result = send_issue_01(server, clock)
    assert clock.waits == []
    assert result.status_code == 429


def test_every_try_carries_the_same_idempotency_key():
    server = ChangingServer([None, None, FakeReply(200, {"id": "abc"})])
    send_issue_01(server, FakeClock())
    keys = []
    for request in server.requests:
        keys.append(request["headers"]["Idempotency-Key"])
    assert keys == ["label-1", "label-1", "label-1"]


def test_without_an_idempotency_key_a_send_is_not_tried_again():
    server = ChangingServer([None])
    email = issue_01_email("delivered@resend.dev")
    send_with_retries(server, FakeClock(), LOCAL, "re_practice", email, "")
    assert len(server.requests) == 1


def test_an_email_lost_on_the_first_try_may_have_been_sent_even_if_the_last_try_never_connects():
    server = ChangingServer([FakeReply(500, {}), None, None])
    result = send_issue_01(server, FakeClock())
    assert result.maybe_sent == True


def test_a_refused_recipient_is_never_tried():
    server = ChangingServer([])
    clock = FakeClock()
    email = issue_01_email("sara.ali@gmail.com")
    send_with_retries(server, clock, LOCAL, "re_practice", email, "label-1")
    assert server.requests == []
    assert clock.waits == []


def test_asking_for_an_unknown_id_is_never_tried_again():
    server = ChangingServer([FakeReply(404, {"message": "Email not found"})])
    get_status_with_retries(server, FakeClock(), LOCAL, "re_practice", "does-not-exist")
    assert len(server.requests) == 1


def test_asking_for_a_status_is_tried_again_after_a_500():
    server = ChangingServer([FakeReply(500, {}), FakeReply(200, {"status": "delivered"})])
    result = get_status_with_retries(server, FakeClock(), LOCAL, "re_practice", "abc")
    assert result.status == "delivered"


# ---- Sending the whole plan: one by one, or a few at once ----


class BusyServer:
    # Stands in for the server when several emails are sent at once. It counts
    # how many are being answered at the same moment, and answers the first
    # emails slowest, so they finish in a different order than they started.
    def __init__(self):
        self.running = 0
        self.most_running = 0
        self.requests = []

    async def post(self, url, headers, json):
        self.requests.append({"url": url, "headers": headers, "json": json})
        self.running = self.running + 1
        self.most_running = max(self.most_running, self.running)
        turns = 40 - len(self.requests)
        while turns > 0:
            await asyncio.sleep(0)  # let the other sends have a turn
            turns = turns - 1
        self.running = self.running - 1
        return FakeReply(200, {"id": "id for " + json["to"][0]})


class FailingAsyncServer:
    # Gives the same reply to every email.
    def __init__(self, status_code):
        self.status_code = status_code
        self.requests = []

    async def post(self, url, headers, json):
        self.requests.append({"url": url, "headers": headers, "json": json})
        return FakeReply(self.status_code, {"message": "no"})


class FakeAsyncClock:
    # Like FakeClock, but for async code.
    def __init__(self):
        self.waits = []

    async def sleep(self, seconds):
        self.waits.append(seconds)


def make_emails(count):
    emails = []
    for number in range(count):
        emails.append(PlannedEmail(f"reader{number}@example.com", "Hello", "Hi"))
    return emails


def make_labels(emails):
    labels = []
    for email in emails:
        labels.append("label for " + email.to)
    return labels


def run_at_once(server, clock, emails, latency, limit):
    labels = make_labels(emails)
    return asyncio.run(send_at_once(server, clock, LOCAL, "re_practice", emails, labels, latency, limit))


def test_results_at_once_are_in_the_order_of_the_plan():
    emails = make_emails(12)
    results = run_at_once(BusyServer(), FakeAsyncClock(), emails, 0, 5)
    ids = []
    for result in results:
        ids.append(result.email_id)
    expected = []
    for email in emails:
        expected.append("id for " + email.to)
    assert ids == expected


def test_never_more_than_5_run_at_once():
    server = BusyServer()
    run_at_once(server, FakeAsyncClock(), make_emails(24), 0, 5)
    assert server.most_running <= 5


def test_at_once_really_does_run_5_together():
    server = BusyServer()
    run_at_once(server, FakeAsyncClock(), make_emails(24), 0, 5)
    assert server.most_running == 5


def test_at_once_sends_every_email_exactly_once():
    server = BusyServer()
    emails = make_emails(24)
    run_at_once(server, FakeAsyncClock(), emails, 0, 5)
    sent_to = []
    for request in server.requests:
        sent_to.append(request["json"]["to"][0])
    wanted = []
    for email in emails:
        wanted.append(email.to)
    assert sorted(sent_to) == sorted(wanted)


def test_at_once_waits_the_latency_before_each_request():
    clock = FakeAsyncClock()
    run_at_once(BusyServer(), clock, make_emails(3), 0.3, 5)
    assert clock.waits == [0.3, 0.3, 0.3]


def test_at_once_never_sends_a_422_again():
    server = FailingAsyncServer(422)
    run_at_once(server, FakeAsyncClock(), make_emails(1), 0, 5)
    assert len(server.requests) == 1


def test_at_once_tries_a_500_3_times_with_the_same_label():
    server = FailingAsyncServer(500)
    run_at_once(server, FakeAsyncClock(), make_emails(1), 0, 5)
    labels = []
    for request in server.requests:
        labels.append(request["headers"]["Idempotency-Key"])
    assert labels == ["label for reader0@example.com"] * 3


def test_at_once_refuses_a_gmail_address_without_asking_the_server():
    server = BusyServer()
    emails = [PlannedEmail("sara.ali@gmail.com", "Hello", "Hi")]
    results = run_at_once(server, FakeAsyncClock(), emails, 0, 5)
    assert server.requests == []
    assert len(results[0].problems) == 1


def test_one_by_one_sends_in_the_order_of_the_plan():
    server = FakeServer(200, {"id": "abc"})
    emails = make_emails(3)
    send_one_by_one(server, FakeClock(), LOCAL, "re_practice", emails, make_labels(emails), 0)
    sent_to = []
    for request in server.requests:
        sent_to.append(request["json"]["to"][0])
    assert sent_to == ["reader0@example.com", "reader1@example.com", "reader2@example.com"]


def test_one_by_one_waits_the_latency_before_each_request():
    clock = FakeClock()
    emails = make_emails(3)
    send_one_by_one(FakeServer(200, {"id": "abc"}), clock, LOCAL, "re_practice", emails, make_labels(emails), 0.3)
    assert clock.waits == [0.3, 0.3, 0.3]


def test_the_same_issue_date_and_reader_always_get_the_same_label():
    first = make_label(date(2026, 12, 7), "issue-01.md", "maria.lopez@example.com")
    second = make_label(date(2026, 12, 7), "issue-01.md", "maria.lopez@example.com")
    assert first == second


def test_another_run_date_gets_a_different_label():
    first = make_label(date(2026, 12, 7), "issue-01.md", "maria.lopez@example.com")
    second = make_label(date(2026, 12, 14), "issue-01.md", "maria.lopez@example.com")
    assert first != second


# ---- The same send, with Resend's own package ----


class FakeSdkClient:
    # Stands in for the part of the resend package that talks to the server.
    # It gives back what the package expects: body, status code, headers.
    def __init__(self, status_code, data, headers={}):
        self.status_code = status_code
        self.body = json.dumps(data).encode()
        self.headers = {"content-type": "application/json"} | headers
        self.requests = []

    def request(self, method, url, headers, json):
        self.requests.append({"url": url, "headers": headers, "json": json})
        return self.body, self.status_code, self.headers


class SilentSdkClient:
    # The package's own client raises a RuntimeError when nobody answers.
    def request(self, method, url, headers, json):
        raise RuntimeError("Request failed: Read timed out.")


def send_issue_01_with_sdk(client, address, to):
    return send_email_with_sdk(client, address, "re_practice", issue_01_email(to), "label-1")


def test_sdk_sends_the_same_email_to_the_same_address_as_our_own_send():
    ours = FakeServer(200, {"id": "abc"})
    send_email(ours, LOCAL, "re_practice", issue_01_email("delivered@resend.dev"), "label-1")
    sdk = FakeSdkClient(200, {"id": "abc"})
    send_issue_01_with_sdk(sdk, LOCAL, "delivered@resend.dev")
    assert sdk.requests[0]["url"] == ours.requests[0]["url"]
    assert sdk.requests[0]["json"] == ours.requests[0]["json"]


def test_sdk_carries_the_idempotency_key():
    client = FakeSdkClient(200, {"id": "abc"})
    send_issue_01_with_sdk(client, LOCAL, "delivered@resend.dev")
    assert client.requests[0]["headers"]["Idempotency-Key"] == "label-1"


def test_sdk_gives_back_the_id_of_a_good_email():
    result = send_issue_01_with_sdk(FakeSdkClient(200, {"id": "abc"}), LOCAL, "delivered@resend.dev")
    assert result.status_code == 200
    assert result.email_id == "abc"


def test_sdk_never_contacts_the_real_resend():
    client = FakeSdkClient(200, {"id": "abc"})
    result = send_issue_01_with_sdk(client, "https://api.resend.com", "delivered@resend.dev")
    assert client.requests == []
    assert len(result.problems) == 1


def test_sdk_never_sends_to_a_gmail_address():
    client = FakeSdkClient(200, {"id": "abc"})
    result = send_issue_01_with_sdk(client, LOCAL, "sara.ali@gmail.com")
    assert client.requests == []
    assert len(result.problems) == 1


def test_sdk_reports_a_422_with_the_servers_reason():
    data = {"statusCode": 422, "name": "validation_error", "message": "Missing required field: subject"}
    result = send_issue_01_with_sdk(FakeSdkClient(422, data), LOCAL, "delivered@resend.dev")
    assert result.status_code == 422
    assert result.problems == ["Missing required field: subject"]
    assert result.maybe_sent == False


def test_sdk_reads_how_long_a_429_asks_us_to_wait():
    data = {"statusCode": 429, "name": "rate_limit_exceeded", "message": "Too many requests"}
    result = send_issue_01_with_sdk(FakeSdkClient(429, data, {"retry-after": "7"}), LOCAL, "delivered@resend.dev")
    assert result.status_code == 429
    assert result.retry_after == "7"


def test_sdk_getting_no_answer_is_not_mistaken_for_a_500():
    result = send_issue_01_with_sdk(SilentSdkClient(), LOCAL, "delivered@resend.dev")
    assert result.status_code == 0
    assert result.maybe_sent == True


def test_sdk_sends_are_tried_again_by_our_own_retries():
    client = FakeSdkClient(500, {"statusCode": 500, "name": "application_error", "message": "broken"})
    email = issue_01_email("delivered@resend.dev")
    send_with_retries(client, FakeClock(), LOCAL, "re_practice", email, "label-1", send=send_email_with_sdk)
    assert len(client.requests) == 3


def test_sdk_sends_the_whole_plan_in_order_one_email_each():
    client = FakeSdkClient(200, {"id": "abc"})
    emails = make_emails(3)
    send_one_by_one(client, FakeClock(), LOCAL, "re_practice", emails, make_labels(emails), 0, send=send_email_with_sdk)
    sent_to = []
    for request in client.requests:
        sent_to.append(request["json"]["to"][0])
    assert sent_to == ["reader0@example.com", "reader1@example.com", "reader2@example.com"]


def test_sdk_gives_each_email_of_the_plan_its_own_label():
    client = FakeSdkClient(200, {"id": "abc"})
    emails = make_emails(2)
    send_one_by_one(client, FakeClock(), LOCAL, "re_practice", emails, make_labels(emails), 0, send=send_email_with_sdk)
    labels = []
    for request in client.requests:
        labels.append(request["headers"]["Idempotency-Key"])
    assert labels == ["label for reader0@example.com", "label for reader1@example.com"]


# ---- Real sending: send-one --real, to one approved address only ----

REAL = "https://api.resend.com"
APPROVED = "owner@gmail.com"  # a made-up inbox: never put a real one in the code


def test_real_sending_to_the_approved_address_is_allowed():
    assert find_refusals(REAL, APPROVED, approved=APPROVED) == []


def test_real_sending_to_any_other_address_is_refused():
    assert len(find_refusals(REAL, "someone.else@gmail.com", approved=APPROVED)) == 1


def test_real_sending_to_a_subscriber_is_refused():
    assert len(find_refusals(REAL, "maria.lopez@example.com", approved=APPROVED)) == 1


def test_real_sending_to_any_other_server_is_refused():
    assert len(find_refusals("https://api.resend.com.evil.com", APPROVED, approved=APPROVED)) == 1


def test_approving_two_addresses_at_once_is_refused():
    both = "owner@gmail.com,someone.else@gmail.com"
    assert len(find_refusals(REAL, both, approved=both)) == 1


def test_the_approved_address_is_still_refused_without_real():
    assert len(find_refusals(LOCAL, APPROVED)) == 1


def test_a_real_send_goes_out_once_with_our_own_code():
    server = FakeServer(200, {"id": "abc"})
    email = issue_01_email(APPROVED)
    send_with_retries(server, FakeClock(), REAL, "a-key", email, "label-1", approved=APPROVED)
    assert len(server.requests) == 1
    assert server.requests[0]["url"] == "https://api.resend.com/emails"


def test_a_real_send_goes_out_once_with_the_sdk():
    client = FakeSdkClient(200, {"id": "abc"})
    email = issue_01_email(APPROVED)
    send_with_retries(client, FakeClock(), REAL, "a-key", email, "label-1", send=send_email_with_sdk, approved=APPROVED)
    assert len(client.requests) == 1
    assert client.requests[0]["url"] == "https://api.resend.com/emails"


def test_a_real_send_to_someone_else_never_reaches_the_server():
    client = FakeSdkClient(200, {"id": "abc"})
    email = issue_01_email("someone.else@gmail.com")
    send_with_retries(client, FakeClock(), REAL, "a-key", email, "label-1", send=send_email_with_sdk, approved=APPROVED)
    assert client.requests == []
