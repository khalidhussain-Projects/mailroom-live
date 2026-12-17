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


def check_preview(issue_text):
    # Rule 2: the SECOND line must be "Preview: ..." of 90 characters or fewer.
    lines = issue_text.split("\n")
    if len(lines) < 2 or lines[1][:8] != "Preview:":
        return ["Preview must be the second line"]

    preview = lines[1][8:].strip()  # the words after "Preview:", no outer spaces
    if preview == "":
        return ["Preview is empty"]
    if len(preview) > 90:
        return [f"Preview is too long: {len(preview)} characters (max 90)"]
    return []


def check_greeting(issue_text):
    # Rule 3: greet the reader with {{first_name}}.
    if "{{first_name}}" in issue_text:
        return []
    return ["Greeting must use {{first_name}}"]


def check_link(issue_text):
    # Rule 4: exactly one main link, written as [Button text](https://...).
    # A link written with http:// still counts as a link, but isn't allowed.
    # .count() tells how many times a piece of text appears.
    links = issue_text.count("](http")
    if links != 1:
        return [f"Must have exactly one link, found {links}"]
    if "](https://" not in issue_text:
        return ["The link must start with https://"]
    return []


def check_footer(issue_text):
    # Rule 5 (footer part only; the sign-off isn't checked yet):
    # the LAST two lines must be the footer.
    lines = issue_text.strip().split("\n")
    if len(lines) < 2:
        return ["Footer is missing from the last two lines"]

    second_last = lines[len(lines) - 2]
    last = lines[len(lines) - 1]
    start = "You're getting this because"
    starts_right = second_last[:len(start)] == start
    has_unsubscribe = "Unsubscribe: {{unsubscribe_url}}" in last

    if starts_right and has_unsubscribe:
        return []
    if has_unsubscribe:
        # The footer is clearly there, but its first line isn't written exactly
        # as the rule says -- e.g. a curly apostrophe in "You’re".
        return [f"Footer line must start exactly with: {start}"]
    return ["Footer is missing from the last two lines"]


def check_signoff(issue_text):
    # Rule 5 (sign-off part), the learner's option B: the two text lines just
    # above the footer (blank lines skipped) must be a closing line ending in
    # a comma, then a sender line. Neither of them may be the link.
    if check_footer(issue_text) != []:
        return []  # no footer to look above; check_footer already reports that

    lines = issue_text.strip().split("\n")
    above_footer = lines[:len(lines) - 2]

    # Keep only the lines that have some text on them.
    text_lines = []
    for line in above_footer:
        if line.strip() != "":
            text_lines.append(line.strip())

    problem = ["Missing sign-off before the footer (a closing line ending in a comma, then a sender line)"]
    if len(text_lines) < 2:
        return problem

    closing = text_lines[len(text_lines) - 2]
    sender = text_lines[len(text_lines) - 1]
    if closing[len(closing) - 1] != ",":
        return problem
    if "](http" in closing or "](http" in sender:
        return problem
    return []
