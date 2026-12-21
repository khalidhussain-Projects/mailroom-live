from mailroom.checks import (
    check_subject,
    check_preview,
    check_greeting,
    check_link,
    check_signoff,
    check_footer,
)


def find_links(text):
    # Pull out every "[button text](https://...)" or "(http://...)" URL.
    links = []
    position = 0
    while True:
        start = text.find("](http", position)
        if start == -1:
            break
        start = start + 2  # move past "]("
        end = text.find(")", start)
        if end == -1:
            break  # no closing ")" -- the link is malformed, stop looking
        links.append(text[start:end])
        position = end
    return links


class Issue:
    def __init__(self, text: str):
        self.text = text
        lines = text.split("\n")

        # None means "the line isn't shaped right at all" -- different from
        # "" which means "the line is shaped right, but empty".
        if lines[0][:8] == "Subject:":
            self.subject = lines[0][8:].strip()
        else:
            self.subject = None

        if len(lines) >= 2 and lines[1][:8] == "Preview:":
            self.preview = lines[1][8:].strip()
        else:
            self.preview = None

        self.body = "\n".join(lines[2:])
        self.links = find_links(self.body)

    def personalize(self, first_name):
        # Fill in the reader's name; {{unsubscribe_url}} is left for later.
        return self.text.replace("{{first_name}}", first_name)


def check_issue(issue):
    # Every rule in docs/email-rules.md, one after another.
    # Adding lists with + joins them into one longer list.
    return (
        check_subject(issue)
        + check_preview(issue)
        + check_greeting(issue)
        + check_link(issue)
        + check_signoff(issue)
        + check_footer(issue)
    )
