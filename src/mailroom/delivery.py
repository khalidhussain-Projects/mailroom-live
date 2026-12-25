from dataclasses import dataclass

import httpx

# The only places a test email may go.
SAFE_ENDINGS = ["@example.com", "@resend.dev"]
SENDER = "onboarding@resend.dev"
REAL_ADDRESS = "https://api.resend.com"  # only for send-one --real

MAX_TRIES = 3   # the first try, and then two more
MAX_WAIT = 60   # seconds; if the server asks for longer, stop and report it


@dataclass
class SendResult:
    status_code: int  # what the server answered; 0 if there was no answer
    email_id: str     # the server's id for the email; "" if there isn't one
    problems: list    # why it was refused or failed; [] if all went well
    maybe_sent: bool  # True if it failed, but the server may have taken the email
    retry_after: str  # how many seconds a 429 asks us to wait; "" if it didn't say


@dataclass
class StatusResult:
    status_code: int  # what the server answered; 0 if there was no answer
    status: str       # e.g. "delivered"; "" if the server didn't give the email back
    problems: list    # why there is no status; [] if all went well
    retry_after: str  # how many seconds a 429 asks us to wait; "" if it didn't say


def is_local_address(address):
    # Only http://localhost, or http://localhost: and then a port number.
    # Checking the whole address stops tricks like http://localhost.evil.com
    if address == "http://localhost":
        return True
    start = "http://localhost:"
    return address[:len(start)] == start and address[len(start):].isdigit()


def is_one_address(to):
    # Exactly one address: one @, and no spaces or commas to hide a second one.
    return to.count("@") == 1 and " " not in to and "," not in to


def is_safe_recipient(to):
    if not is_one_address(to):
        return False
    for ending in SAFE_ENDINGS:
        if to.endswith(ending) and to != ending:
            return True
    return False


def find_refusals(address, to, approved=""):
    # The two guards. [] means it's fine to send.
    refusals = []
    if approved:
        # A real send: only to Resend itself, and only to the one approved address.
        if address != REAL_ADDRESS:
            refusals.append(f"Refused: a real send only goes to {REAL_ADDRESS}.")
        if to != approved or not is_one_address(to):
            refusals.append(f"Refused: {to} is not the one approved address.")
        return refusals

    if not is_local_address(address):
        refusals.append(f"Refused: {address} is not localhost.")
    if not is_safe_recipient(to):
        refusals.append(f"Refused: {to} is not at @example.com or @resend.dev.")
    return refusals


def describe_no_answer(address):
    return f"Nobody answered at {address}. Is the server running?"


def describe_lost_answer(address):
    return f"The connection to {address} broke before the answer came back."


def read_retry_after(reply):
    if reply.status_code == 429:
        return reply.headers.get("Retry-After", "")
    return ""


def is_worth_retrying(status_code):
    # 0 means there was no answer. Every 4xx except 429 will only fail again.
    return status_code == 0 or status_code == 429 or status_code >= 500


def seconds_to_wait(tries, retry_after):
    # Do what a 429 asks. Otherwise wait longer each time: 1 second, then 2.
    if retry_after.isdecimal():
        return int(retry_after)
    return 2 ** (tries - 1)


def next_wait(result, tries):
    # How many seconds to wait before trying again. None means: stop trying.
    if tries >= MAX_TRIES or not is_worth_retrying(result.status_code):
        return None
    wait = seconds_to_wait(tries, result.retry_after)
    if wait > MAX_WAIT:
        return None
    return wait


def build_headers(key, idempotency_key):
    headers = {"Authorization": "Bearer " + key}
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    return headers


def build_body(email):
    return {
        "from": SENDER,
        "to": [email.to],
        "subject": email.subject,
        "text": email.text,
    }


def read_send_reply(reply):
    # Turn the server's answer to a send into a SendResult.
    if reply.status_code != 200:
        # A 5xx can happen after the server has already taken the email.
        maybe_sent = reply.status_code >= 500
        return SendResult(reply.status_code, "", [reply.text], maybe_sent, read_retry_after(reply))
    return SendResult(reply.status_code, reply.json()["id"], [], False, "")


def send_email(client, address, key, email, idempotency_key="", approved=""):
    # The guards run in here, so no command can send without them.
    refusals = find_refusals(address, email.to, approved)
    if refusals:
        return SendResult(0, "", refusals, False, "")
    try:
        reply = client.post(
            address + "/emails",
            headers=build_headers(key, idempotency_key),
            json=build_body(email),
        )
    except httpx.ConnectError:
        return SendResult(0, "", [describe_no_answer(address)], False, "")
    except httpx.TransportError:
        return SendResult(0, "", [describe_lost_answer(address)], True, "")
    return read_send_reply(reply)


def send_with_retries(client, clock, address, key, email, idempotency_key, latency=0, send=send_email, approved=""):
    # approved is only for send-one --real: the one real address it may send to.
    # send is the function that does one try: our own, or the SDK's twin of it.
    # clock is the time module, passed in so that tests don't really wait.
    # latency is an extra wait before each request, to pretend the server is slow.
    if latency:
        clock.sleep(latency)
    result = send(client, address, key, email, idempotency_key, approved)
    # Without an idempotency key a retry could send the email twice, so: one try.
    if find_refusals(address, email.to, approved) or not idempotency_key:
        return result

    tries = 1
    maybe_sent = result.maybe_sent
    wait = next_wait(result, tries)
    while wait is not None:
        clock.sleep(wait + latency)
        result = send(client, address, key, email, idempotency_key, approved)
        tries = tries + 1
        # If any failed try may have arrived, the whole send may have arrived.
        maybe_sent = maybe_sent or result.maybe_sent
        wait = next_wait(result, tries)

    if result.problems:
        result.maybe_sent = maybe_sent
    return result


# The two functions below are the async twins of the two above: the same steps,
# with await at each wait, so other sends can carry on meanwhile.


async def send_email_async(client, address, key, email, idempotency_key=""):
    refusals = find_refusals(address, email.to)
    if refusals:
        return SendResult(0, "", refusals, False, "")
    try:
        reply = await client.post(
            address + "/emails",
            headers=build_headers(key, idempotency_key),
            json=build_body(email),
        )
    except httpx.ConnectError:
        return SendResult(0, "", [describe_no_answer(address)], False, "")
    except httpx.TransportError:
        return SendResult(0, "", [describe_lost_answer(address)], True, "")
    return read_send_reply(reply)


async def send_with_retries_async(client, clock, address, key, email, idempotency_key, latency=0):
    # Here clock is the asyncio module: its sleep lets other sends carry on.
    if latency:
        await clock.sleep(latency)
    result = await send_email_async(client, address, key, email, idempotency_key)
    if find_refusals(address, email.to) or not idempotency_key:
        return result

    tries = 1
    maybe_sent = result.maybe_sent
    wait = next_wait(result, tries)
    while wait is not None:
        await clock.sleep(wait + latency)
        result = await send_email_async(client, address, key, email, idempotency_key)
        tries = tries + 1
        maybe_sent = maybe_sent or result.maybe_sent
        wait = next_wait(result, tries)

    if result.problems:
        result.maybe_sent = maybe_sent
    return result


def get_email_status(client, address, key, email_id):
    # Ask for the email back by its id. Asks once.
    if not is_local_address(address):
        return StatusResult(0, "", [f"Refused: {address} is not localhost."], "")
    try:
        reply = client.get(
            address + "/emails/" + email_id,
            headers={"Authorization": "Bearer " + key},
        )
    except httpx.ConnectError:
        return StatusResult(0, "", [describe_no_answer(address)], "")
    except httpx.TransportError:
        return StatusResult(0, "", [describe_lost_answer(address)], "")

    if reply.status_code == 200:
        return StatusResult(200, reply.json()["status"], [], "")
    if reply.status_code == 404:
        return StatusResult(404, "", ["404: Email not found"], "")
    # Any other answer: report the code and exactly what the server said.
    problem = f"{reply.status_code}: {reply.text}"
    return StatusResult(reply.status_code, "", [problem], read_retry_after(reply))


def get_status_with_retries(client, clock, address, key, email_id):
    # Asking twice changes nothing on the server, so no idempotency key needed.
    result = get_email_status(client, address, key, email_id)
    if not is_local_address(address):
        return result

    tries = 1
    wait = next_wait(result, tries)
    while wait is not None:
        clock.sleep(wait)
        result = get_email_status(client, address, key, email_id)
        tries = tries + 1
        wait = next_wait(result, tries)
    return result
