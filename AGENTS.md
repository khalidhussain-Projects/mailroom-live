# AGENTS.md — mailroom-live

## What this project is

A learning project. The code in this repo is being built incrementally while
learning programming fundamentals from the Panaversity "Agent Factory"
curriculum, Chapter 13 — Programming Fundamentals in the AI Era:
https://agentfactory.panaversity.org/building-ai-workers/programming-fundamentals/

The eventual subject matter is a "mailroom" (processing/sorting mail), but
right now the project is mainly a vehicle for practicing programming
fundamentals in Python, one concept at a time.

## Current concept level — IMPORTANT, read before writing any code

The learner has completed **Chapter 13 and Chapter 14 up to 14.9**
(modules, types, classes, data models and schemas, errors as design, JSON
and REST APIs, async and await, reading SDK-shaped code), plus **reading `sys.argv` command-line arguments** (introduced
ad hoc to build the `subscribers` command — not a numbered lesson in the
course, but taught in plain terms before use). Any code written in this
repo, by a human or an AI assistant, **must only use concepts covered
through this point**:

Allowed so far:
- Values, types, and variables (13.3)
- `if` / `elif` / `else`, `and` / `or`, truthy/falsy empty values (13.4, 13.5)
- `while` loops and `for` loops (13.4, 13.5)
- Functions: defining them, parameters, return values, reading a function
  signature as a "contract" (13.6)
- Lists and dictionaries: creation, indexing, lookups, missing keys, sorting
  (13.7)
- Reading files: `open()`, `.read()` (13.8)
- Command-line arguments: `import sys`, `sys.argv` as a list of the words
  typed after the program name
- Exit codes: `sys.exit(0)` for "all good", `sys.exit(1)` for "something is
  wrong" (taught in plain terms for the `check` command)
- Small string/list helpers used in the issue checks: `.count()` on text,
  joining lists with `+`

- Dates (13.9, started): `from datetime import date, timedelta`,
  `date(y, m, d)`, comparing dates, `timedelta(days=n)`, `.weekday()`,
  `date.fromisoformat()`, and `date.today()` (command line only — see rule below)
- Tests with pytest: a test is a plain function whose name starts with
  `test_`, holding an `assert`. pytest finds and runs them; no fixtures,
  decorators, or other pytest features yet
- Classes (started, ahead of the course's own pace — taught in plain terms
  before use): defining a class, `self`, writing `__init__` by hand to parse
  something, writing a method (e.g. `Issue.personalize`), and `@dataclass`
  as a shortcut for a data-only class (e.g. `SignupResult`). No inheritance,
  no other dataclass/class features yet.
- Pydantic (started, ahead of the course's own pace — taught in plain terms
  before use): a `BaseModel` class whose fields are checked the moment one
  is built, and `@field_validator` for a custom check on one field (e.g.
  `Signup` in `signups.py`). Added with `uv add pydantic`. Pydantic,
  httpx and resend are the only third-party packages allowed so far.
- try/except (14.6): `try:`
  runs some code; if it raises an error partway through, Python jumps to
  the matching `except SomeError:` instead of crashing, and carries on from
  there. Used to catch Pydantic's `ValidationError` when a row
  fails the `Signup` model, so the bad row can be reported instead of
  crashing the program — and httpx's `ConnectError` / `TransportError` when
  the email server doesn't answer. Since 14.6, other errors may be caught
  too, but only by name and on purpose, never with a bare `except:`.
- Waiting and random labels (taught in plain terms before use):
  `time.sleep(seconds)` and `uuid.uuid4()`. Only `commands.py` imports them;
  the clock is passed in to `delivery.py`, so tests never really wait.
- Writing files and JSON (covered by 14.7): `open(path, "w")` and
  `.write()`, making a folder with `os.makedirs(..., exist_ok=True)`, and
  `json.dumps(..., indent=2)` to turn lists and dictionaries into JSON text.
  Only `commands.py` writes files.
- Web requests with httpx (started, narrowly — taught in plain terms before
  use): `client.post(...)` and `client.get(...)`, status codes, `.json()` on
  a reply, and a Bearer header. Only for the email server.
- Async and await (14.8): `async def`, `await`, `asyncio.run(main())`,
  `asyncio.gather(...)` to let several waits overlap, and
  `async with asyncio.timeout(seconds)` for a time limit. Run slow calls at
  the same time only when none needs another's answer, give every network
  call a deadline, and check that every async call is awaited. Used by
  `send --at-once`.
- A semaphore (taught in plain terms before use): `asyncio.Semaphore(n)` is a
  gate with `n` passes; `async with gate:` takes one and gives it back.
- Reading SDK-shaped code (14.9). The lesson teaches recognising these shapes
  and saying what each does, so explain one in plain terms before writing a
  new one here:
  - client class: one object every call goes through (`httpx.AsyncClient`)
  - async method: makes one request, and you `await` the answer
  - generator: `yield` hands out results one at a time, read with `for` or
    `async for`
  - context manager: `with` / `async with` closes what it opened, even after
    an error
  - wrapper: adds a step around a call, such as a retry; in Python often a
    decorator, a line starting with `@` above a function

  For any SDK, ask: does it check the shape of each answer, which status codes
  does it retry and how many times, does every call have a deadline, and does
  it close what it opens? Whatever it doesn't do, our code must do.
- Environment variables: `os.environ.get(name, default)`. Only `commands.py`
  reads them.

Explicitly **not yet covered — do not use until the learner has done the
corresponding lesson**:
- Lesson 14.10 and anything after it
- Third-party packages other than Pydantic, httpx and resend (see above)

As the learner progresses through later lessons, update this section to
reflect the new ceiling.

## How to teach / how to work on this project

- **Teach-first rule:** if a task requires a concept not yet covered above,
  explain that concept first, in plain terms, before writing or showing code
  that uses it. Don't silently introduce new syntax.
- **Method: PRIMM-AI** (Predict → Run → Investigate → Modify → Make, with AI
  assistance). For any new or non-trivial piece of code:
  1. **Predict** — ask what the learner thinks will happen before running it.
  2. **Run** — actually run it.
  3. **Investigate** — look at the real output together and explain it.
  4. **Modify** — make a small, deliberate change to deepen understanding.
  5. **Make** — have the learner build something new using the concept.
- Do **not** connect to or use the AgentFactory MCP connector for this
  project — the learner has explicitly opted out of it for this work.
- **Dates rule: never read today's date inside the logic.** Logic functions
  (everything in `src/mailroom/` except `commands.py`) must take the run date
  as a parameter. Only the command line
  (`get_run_date` in `commands.py`) may call `date.today()`, and only when
  `--run-date` isn't given.
  This keeps the tests in `test_mailroom.py` able to check any date.
- **Real dates only in the logic.** The learner decided that logic functions
  (e.g. `count_joined_since`, `next_send_date`) take a real `date`, never
  text like `"2026-11-20"` — accepting text there could hide a bug. Text
  becomes a date in one place only: `get_run_date` in `commands.py`. Passing
  text straight to a logic function is allowed to crash. Tested by
  `test_30_days_before_nov_20_as_text_counts_7_people`, which sends the text
  through `get_run_date` first.
- **Length means Python's `len()`.** The learner decided that every length
  limit in `docs/email-rules.md` (e.g. Subject ≤ 50, Preview ≤ 90) is counted
  the way `len()` counts, not as the characters a reader sees. So `👍🏽`
  (thumbs-up + skin-tone patch) counts as 2. Tested by
  `test_skin_tone_emoji_counts_as_two_characters`.
- **The learner owns the test cases.** The learner decides the test cases
  and their expected answers. Never change an expected answer to make a
  test pass — change the code instead. If an expected answer looks wrong,
  stop and say so, and let the learner decide.
- **When something breaks, show the full error first.** Paste the complete
  traceback exactly as printed, before changing any code or data.
- Keep code simple and readable over clever. No premature abstractions,
  no error handling beyond what's been taught.
- **Pass `Subscriber` and `Issue` objects around, never raw rows or raw
  text.** A CSV row becomes a `Subscriber` (a `@dataclass`) and an issue
  file's text becomes an `Issue` (subject, preview, body, links,
  `personalize(first_name)`) as soon as it's read — see `commands.py`.
  Every other function takes and returns these objects, not raw strings
  or hand-split CSV columns, so the parsing logic exists in exactly one
  place (`parse_subscribers` and `Issue.__init__`).
- **One module per job.** `mailroom.py` grew into four jobs, so it's split
  into one module per job under `src/mailroom/`: subscribers and dates,
  the issue, the checks, and the commands (see Project structure below).
  A new job gets its own module rather than being folded into an existing
  one.
- **Only the commands module prints.** `commands.py` is the one place that
  calls `print()` (or writes to a file, once writing is taught). Every
  other module is pure logic: it takes values in and returns values out,
  and never talks to the screen or the filesystem directly — except
  `read_subscribers`, which lives in `commands.py` because it's the only
  module that ever calls it.
- **Data from outside goes through the model before any code uses it.**
  Anything that comes from outside the program (a CSV file, a signup
  export, typed-in text) is turned into a model object first — e.g. a
  signup row becomes a `Subscriber` — and only then does any other code
  look at it. A row the model rejects is reported, never used.
- **Report every problem with its row. No traceback for a user's mistake.**
  Bad data is a report, not a crash: reading subscribers gives back the
  good ones *and* every problem, each naming its row and field. A command
  prints all the problems and exits with 1. A mistake that stops
  everything (the file doesn't exist, or its columns are wrong) prints
  one plain sentence, with no traceback, and exits with 2.
- **The key and the address come from the environment.** `RESEND_API_KEY`
  and `RESEND_API_URL`, defaulting to `re_practice` and
  `http://localhost:4000`. Never write a real key in the code or in git.
- **Sending works only against localhost, except `send-one --real`.**
  `send_email` in `delivery.py` refuses any other address, and any recipient not at `@example.com` or
  `@resend.dev`. Never remove or go around these guards. Tests must not need
  the server: they use the `FakeServer` class in `test_mailroom.py`.
- **Handle each status on purpose. Never retry a 4xx, except `429`.** Code
  that talks to the email server decides what to do for each status code it
  can get back, and prints what the server answered (e.g. `404`, "Email not
  found"), instead of treating every failure the same:
  - **2xx:** it worked. Carry on.
  - **4xx** (e.g. `422` no subject, `404` unknown id): the request itself is
    wrong, so the same one will fail again. Report it and stop.
  - **`429`** (too many requests): the request is fine, but too fast. Wait as
    long as the server's `Retry-After` header says, then try again.
  - **5xx, or nobody answers:** the problem may pass. Wait, then try again,
    waiting longer each time.
  - **Always stop after a few tries**, then report the failure in one plain
    sentence.
  - **Never send the same email twice.** The server may have taken an email
    even though its answer got lost, so every retry of a send must carry the
    same `Idempotency-Key` header as the first try. No key, no retry.

  Built in `delivery.py`: 3 tries at most, waiting 1 then 2 seconds; a
  `Retry-After` longer than 60 seconds is reported, not waited for.
- **Send with a limit on how many at once.** Never start the whole list
  together: every group of overlapping sends goes through an
  `asyncio.Semaphore` (`send_at_once` in `send_many.py`), and a send keeps its
  pass until it's completely done, retries included. The results come back in
  the plan's order, whichever send finishes first. Each email of a plan has
  the label `run date/issue file/address` (`make_label`), so running the same
  send again doesn't send anyone a second email.
- **Real sending: one email, to one approved address.** The learner approved
  `send-one --real`, to their own inbox only. It needs a real key in
  `RESEND_API_KEY` and that exact address in `RESEND_REAL_TO`; anything else
  is refused. Both live in the learner's terminal, never in the code, the
  tests, the notes or git, because this repo is public. `send` (the whole
  list) must never accept `--real`. An AI assistant never adds another
  address or widens this without the learner's clear yes.
- **Resend's own package only through `send_email_with_sdk`.** If nobody sets
  its address, the `resend` package talks to the real Resend. So only
  `delivery_sdk.py` calls it, after the same two guards, and it always sets
  the address. The package never retries and waits 30 seconds unless told
  otherwise, so we give it `timeout=5` and use our own `send_with_retries`.
- **What the Subscriber model accepts (learner's decisions).** An email
  is accepted only in the normal shape: an `@` and a dot after it, with no
  spaces (`maria.lopez@example.com` yes; `maria.lopez@example`,
  `maria.lopez.example.com`, ` maria.lopez@example.com` no). The group must
  be one of the three exactly as written (`Frequent Travellers` is
  rejected). The joining date must be a real date and **not in the
  future** — measured from the run date that's passed in, never today's
  date. Consent must not be empty. Tested by the signup and email tests
  at the end of `test_mailroom.py`.

## Tooling

- **Package/project manager:** [uv](https://docs.astral.sh/uv/). Do not use
  bare `pip` or `venv` directly — use `uv` commands instead:
  - `uv run mailroom` — run the program (creates/uses `.venv` automatically)
  - `uv add <package>` — add a dependency
  - `uv sync` — install dependencies from the lock file
  - `uv run pytest` — run the tests (pytest is a dev dependency)
  - `uv run pyright` — check the code for type mistakes without running it
    (pyright is a dev dependency)
- **Tests:** the checks are now pytest tests in `test_mailroom.py` (the old
  `check.py` script is gone). One test per behavior, each named for the
  behavior it checks, e.g. `test_february_30_is_rejected`. Add a new behavior
  as a new test function, not as an extra `assert` in an existing one.
- **Python version:** 3.14 (latest stable at project creation), pinned in
  `.python-version` and `pyproject.toml` (`requires-python = ">=3.14"`).
- **Entry point:** installed as a console script named `mailroom` (see
  `[project.scripts]` in `pyproject.toml`, pointing at `mailroom.commands:main`).
  Run it with `uv run mailroom ...`. `commands.py` still has a
  `main()` function guarded by `if __name__ == "__main__":`.

## Project structure

The project root **is** this `mailroom` folder (not a nested subfolder) —
`.git` and the uv project both live here directly. The package itself lives
under `src/mailroom/`, one module per job:

```
mailroom/                (a.k.a. mailroom-live project root)
├── src/
│   └── mailroom/
│       ├── __init__.py
│       ├── subscribers_and_dates.py  # Subscriber dataclass, parse_subscribers, subscriber
│       │                             #   counting, joined_on dates, next-send date
│       ├── checks.py                 # the individual rule checks: check_subject … check_footer,
│       │                             #   each taking an Issue object
│       ├── issue.py                  # the Issue class (subject, preview, body, links,
│       │                             #   personalize), and check_issue: runs every check on one
│       ├── sending.py                # build_send_plan: checks the issue, then one PlannedEmail
│       │                             #   (to, subject, body with every placeholder filled) per
│       │                             #   subscriber; no entries if the check fails
│       ├── delivery.py               # send_email (guards first, then POST /emails) and
│       │                             #   get_email_status (GET the email back by its id): one
│       │                             #   try each; the ..._with_retries versions try again,
│       │                             #   and the ..._async versions are for sending at once
│       ├── delivery_sdk.py           # send_email_with_sdk: the same one-try send, made by
│       │                             #   Resend's own package
│       ├── send_many.py              # sends a whole plan: send_one_by_one, and send_at_once
│       │                             #   (asyncio, never more than a limit at the same time)
│       ├── signups.py                # the Signup Pydantic model (validates one row from
│       │                             #   outside) and import_signups: builds a SignupResult
│       │                             #   (accepted/rejected + reason) for every row
│       └── commands.py               # reads files, parses CLI words, prints, and main(). Commands:
│                                     #   uv run mailroom subscribers [--since-days N] [--run-date YYYY-MM-DD]
│                                     #   uv run mailroom next-send [--run-date YYYY-MM-DD]
│                                     #   uv run mailroom check <issue file>   (prints problems + exit 1, or OK + exit 0)
│                                     #   uv run mailroom import <signups file> [--run-date YYYY-MM-DD]
│                                     #     (prints each row as accepted or rejected, with the reason)
│                                     #   uv run mailroom send <issue file> --dry-run [--run-date YYYY-MM-DD]
│                                     #     (checks the issue, then writes outbox/plan.json)
│                                     #   uv run mailroom send <issue file> [--run-date YYYY-MM-DD]
│                                     #     [--latency SECONDS] [--at-once N | --sdk]
│                                     #     (sends the whole plan to the practice server, one by one
│                                     #     or at most N at once, and prints the time it took;
│                                     #     --sdk uses Resend's own package, one by one only)
│                                     #   uv run mailroom send-one <issue file> --to <address> [--sdk] [--real]
│                                     #     (sends one email to the practice server, prints the
│                                     #     status code, the id, and the email's status)
├── test_mailroom.py    # pytest tests, one per behavior (run: uv run pytest)
├── data/               # subscribers.csv, leads.csv, and new-signups.csv
├── docs/
│   └── email-rules.md  # the rules every newsletter issue must follow
├── outbox/             # plan.json written by `send --dry-run` (not in git)
├── issues/             # newsletter issues, e.g. issue-01.md
├── pyproject.toml      # project metadata + dependencies, and the mailroom script entry point (managed by uv)
├── uv.lock             # exact locked dependency versions (do not hand-edit)
├── .python-version     # pins the Python version for uv
├── .gitignore
├── README.md
└── AGENTS.md           # this file
```

## Git / GitHub

- Repo is public on GitHub under the `khalidhussain-Projects` account,
  pushed via the `gh` CLI.
- Commit normally as work progresses; no special branching strategy yet
  (solo learning project, work directly on `main` unless told otherwise).
