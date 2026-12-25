import asyncio

from mailroom.delivery import send_email, send_with_retries, send_with_retries_async


def send_one_by_one(client, clock, address, key, emails, labels, latency, send=send_email):
    # send does one try: our own send_email, or the SDK's twin of it.
    # labels[0] belongs to emails[0], and so on. The waits add up.
    results = []
    for email, label in zip(emails, labels):
        results.append(send_with_retries(client, clock, address, key, email, label, latency, send=send))
    return results


async def send_at_once(client, clock, address, key, emails, labels, latency, limit):
    # The gate has `limit` passes. A send takes one, and gives it back when it
    # is completely done, retries included. So never more than `limit` at once.
    gate = asyncio.Semaphore(limit)

    async def send_through_gate(email, label):
        async with gate:
            return await send_with_retries_async(client, clock, address, key, email, label, latency)

    waiting = []
    for email, label in zip(emails, labels):
        waiting.append(send_through_gate(email, label))  # no await yet: only a ticket
    # gather gives the results back in the order of the tickets (the plan's
    # order), whichever send finishes first.
    return await asyncio.gather(*waiting)
