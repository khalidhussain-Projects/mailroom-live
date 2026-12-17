from mailroom.checks import (
    check_subject,
    check_preview,
    check_greeting,
    check_link,
    check_signoff,
    check_footer,
)


def check_issue(issue_text):
    # Every rule in docs/email-rules.md, one after another.
    # Adding lists with + joins them into one longer list.
    return (
        check_subject(issue_text)
        + check_preview(issue_text)
        + check_greeting(issue_text)
        + check_link(issue_text)
        + check_signoff(issue_text)
        + check_footer(issue_text)
    )
