from dataclasses import dataclass

# The only places a test email may go.
SAFE_ENDINGS = ["@example.com", "@resend.dev"]
SENDER = "onboarding@resend.dev"


@dataclass
class SendResult:
    status_code: int  # what the server answered; 0 if nothing was sent
    email_id: str     # the server's id for the email; "" if there isn't one
    problems: list    # why it was refused or failed; [] if all went well


def is_local_address(address):
    # Only http://localhost, or http://localhost: and then a port number.
    # Checking the whole address stops tricks like http://localhost.evil.com
    if address == "http://localhost":
        return True
    start = "http://localhost:"
    return address[:len(start)] == start and address[len(start):].isdigit()


def is_safe_recipient(to):
    # Exactly one address: one @, and no spaces or commas to hide a second one.
    if to.count("@") != 1 or " " in to or "," in to:
        return False
    for ending in SAFE_ENDINGS:
        if to.endswith(ending) and to != ending:
            return True
    return False


def find_refusals(address, to):
    # The two guards. [] means it's fine to send.
    refusals = []
    if not is_local_address(address):
        refusals.append(f"Refused: {address} is not localhost.")
    if not is_safe_recipient(to):
        refusals.append(f"Refused: {to} is not at @example.com or @resend.dev.")
    return refusals


def send_email(client, address, key, email):
    # The guards run in here, so no command can send without them.
    refusals = find_refusals(address, email.to)
    if refusals:
        return SendResult(0, "", refusals)

    reply = client.post(
        address + "/emails",
        headers={"Authorization": "Bearer " + key},
        json={
            "from": SENDER,
            "to": [email.to],
            "subject": email.subject,
            "text": email.text,
        },
    )
    if reply.status_code != 200:
        return SendResult(reply.status_code, "", [reply.text])
    return SendResult(reply.status_code, reply.json()["id"], [])


def get_email_status(client, address, key, email_id):
    # Ask for the email back by its id. Returns "" if the server won't give it.
    if not is_local_address(address):
        return ""
    reply = client.get(
        address + "/emails/" + email_id,
        headers={"Authorization": "Bearer " + key},
    )
    if reply.status_code != 200:
        return ""
    return reply.json()["status"]
