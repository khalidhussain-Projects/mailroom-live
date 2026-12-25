from dataclasses import dataclass
from datetime import date

from pydantic import BaseModel, ValidationError, field_validator

from mailroom.subscribers_and_dates import GROUPS

# The columns every signups file must have (in any order).
REQUIRED_COLUMNS = ["first_name", "last_name", "email", "group", "joined_on", "consent"]


class Signup(BaseModel):
    # A signup row that has passed every check below -- the shape every
    # accepted row must have. Pydantic checks these the moment one is built.
    first_name: str
    last_name: str
    email: str
    group: str
    joined_on: date  # Pydantic itself rejects text that isn't a real date
    consent: str

    @field_validator("first_name")
    @classmethod
    def first_name_must_not_be_empty(cls, value):
        # Only spaces counts as empty too (the learner's rule).
        if value.strip() == "":
            raise ValueError("first name must not be empty")
        return value

    @field_validator("last_name")
    @classmethod
    def last_name_must_not_be_empty(cls, value):
        if value.strip() == "":
            raise ValueError("last name must not be empty")
        return value

    @field_validator("email")
    @classmethod
    def email_must_look_real(cls, value):
        if " " in value:
            raise ValueError("email must not contain a space")
        if "@" not in value:
            raise ValueError("email must contain @")
        domain = value.split("@")[1]
        if "." not in domain:
            raise ValueError("email must have a dot after the @")
        if domain != "example.com":
            raise ValueError(f"email domain must be example.com, not {domain!r}")
        return value

    @field_validator("group")
    @classmethod
    def group_must_be_one_of_ours(cls, value):
        if value not in GROUPS:
            raise ValueError(f"group must be one of {GROUPS}, not {value!r}")
        return value

    @field_validator("consent")
    @classmethod
    def consent_must_not_be_empty(cls, value):
        if value.strip() == "":  # only spaces counts as empty too
            raise ValueError("consent must not be empty")
        return value


@dataclass
class SignupResult:
    first_name: str
    last_name: str
    accepted: bool
    reasons: list  # every reason the row was rejected; [] when accepted


def is_future_joining_date(joined_on, run_date):
    # Our own rule: a joining date after the run date is rejected. This
    # can't live inside the Signup model -- see AGENTS.md's dates rule and
    # the explanation given alongside this change.
    return joined_on > run_date


def import_signups(content, run_date):
    # Turn the raw CSV text into a list of SignupResult objects, one per row.
    # Every row goes through the Signup model first; a row it rejects is
    # reported, never used.
    lines = content.strip().split("\n")
    header = lines[0].split(",")
    data_lines = lines[1:]  # drop the header row

    first_column = header.index("first_name")
    last_column = header.index("last_name")
    email_column = header.index("email")
    group_column = header.index("group")
    joined_column = header.index("joined_on")
    consent_column = header.index("consent")

    results = []
    for line in data_lines:
        columns = line.split(",")
        first_name = columns[first_column]
        last_name = columns[last_column]

        try:
            signup = Signup(
                first_name=first_name,
                last_name=last_name,
                email=columns[email_column],
                group=columns[group_column],
                joined_on=columns[joined_column],
                consent=columns[consent_column],
            )
        except ValidationError as error:
            reasons = []
            for failure in error.errors():
                # Pydantic starts our own messages with "Value error, " -- cut it off.
                reasons.append(failure["msg"].removeprefix("Value error, "))
            results.append(SignupResult(first_name, last_name, False, reasons))
            continue

        if is_future_joining_date(signup.joined_on, run_date):
            results.append(SignupResult(first_name, last_name, False, ["joining date is in the future"]))
        else:
            results.append(SignupResult(first_name, last_name, True, []))

    return results


@dataclass
class Problem:
    line: int     # the line in the file, counting the header as line 1
    field: str    # the column that is wrong, e.g. "email"
    message: str  # what is wrong with it, in plain words


@dataclass
class SignupReport:
    good: list      # the Signup objects that passed every check
    problems: list  # one Problem for every thing that is wrong


def missing_columns(content):
    # Return the required columns the file's header doesn't have.
    # An empty list means the columns are fine.
    header = content.strip().split("\n")[0].split(",")
    missing = []
    for column in REQUIRED_COLUMNS:
        if column not in header:
            missing.append(column)
    return missing


def check_signups(content, run_date):
    # Turn the raw CSV text into a report: the good signups, plus every
    # problem with its line and field. Bad data never crashes this.
    # Call missing_columns first -- this expects the right columns.
    lines = content.strip().split("\n")
    header = lines[0].split(",")

    good = []
    problems = []
    line_number = 1  # the header is line 1
    for line in lines[1:]:
        line_number = line_number + 1
        columns = line.split(",")

        try:
            signup = Signup(
                first_name=columns[header.index("first_name")],
                last_name=columns[header.index("last_name")],
                email=columns[header.index("email")],
                group=columns[header.index("group")],
                joined_on=columns[header.index("joined_on")],
                consent=columns[header.index("consent")],
            )
        except ValidationError as error:
            # Pydantic gathers every field that failed, not just the first.
            for failure in error.errors():
                field = str(failure["loc"][0])  # the name of the field that failed, as text
                problems.append(Problem(line_number, field, failure["msg"]))
            continue

        if is_future_joining_date(signup.joined_on, run_date):
            problems.append(Problem(line_number, "joined_on", "joining date is in the future"))
        else:
            good.append(signup)

    return SignupReport(good, problems)
