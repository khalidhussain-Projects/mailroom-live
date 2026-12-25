import resend
from resend.exceptions import ResendError

from mailroom.delivery import SENDER, SendResult, describe_no_answer, find_refusals


def find_retry_after(headers):
    # A header's name may be written Retry-After or retry-after.
    for name in headers:
        if name.lower() == "retry-after":
            return headers[name]
    return ""


def send_email_with_sdk(client, address, key, email, idempotency_key="", approved=""):
    # The twin of send_email in delivery.py: one try, made by Resend's package.
    # The same guards run first, because the package has none.
    refusals = find_refusals(address, email.to, approved)
    if refusals:
        return SendResult(0, "", refusals, False, "")

    # Always set the address: without it the package picks one by itself.
    resend.api_url = address
    resend.api_key = key
    resend.default_http_client = client

    params: resend.Emails.SendParams = {
        "from": SENDER,
        "to": [email.to],
        "subject": email.subject,
        "text": email.text,
    }
    options: resend.Emails.SendOptions = {}
    if idempotency_key:
        options = {"idempotency_key": idempotency_key}

    try:
        reply = resend.Emails.send(params, options)
    except ResendError as error:
        # With no answer at all, the package still says "500". Only the
        # error's type shows that the server never answered.
        if error.error_type == "HttpClientError":
            return SendResult(0, "", [describe_no_answer(address)], True, "")
        code = int(error.code)
        return SendResult(code, "", [error.message], code >= 500, find_retry_after(error.headers))
    return SendResult(200, reply["id"], [], False, "")
