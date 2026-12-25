# Predictions

## Sending one good email to the Resend server (2026-12-23)

**Question:** What will the server send back for a good email: which status
code, and what in the body?

**My prediction:**

- Status code: 200
- Body: a parcel number (a number for that email, so I can ask about it later)

**What really happened:**

- Status code: 200 (`200 OK`)
- Body: `{"id":"fd6c9b29-8ef7-42a6-b329-c6ef91e2a788"}`

## Running mailroom send-one (2026-12-23)

**Question:** What will the email's status be when sending to
delivered@resend.dev? What happens when sending to maria.lopez@gmail.com, and
does the server ever hear about it?

**My prediction:**

- First: delivered
- Second: refused, and the server never hears about it

**What really happened:**

- First: status code 200, an id, and email status `delivered`
- Second: "Refused: maria.lopez@gmail.com is not at @example.com or
  @resend.dev." The server had 2 emails before and the same 2 after, so it
  never heard about it.

## Sending to an address that bounces (2026-12-23)

**Question:** What will send-one print for bounced@resend.dev: which status
code, is there an id, and what is the email's status?

**My prediction:**

- Status code: 200
- Id: yes
- Email status: bounced

**What really happened:**

```
Status code: 200
Id: 194e0e04-eb7e-40da-b82c-8dc8a39c034d
Email status: delivered
```

I got the 200 and the id right, but the status was `delivered`, not `bounced`.
The practice server's code marks every email it accepts as delivered straight
away (unless it's scheduled for later). It never looks at who the email is to.

## When sending goes wrong (2026-12-24)

**Question:** Which status code comes back for an email with no subject, for
an id that does not exist, and when the server is switched off?

**My prediction:**

- No subject: starts with 4
- An id that does not exist: starts with 4
- Server switched off: starts with 5

**What really happened:**

- No subject: `422`, "Missing required field: subject". The server still had
  4 emails, so nothing was sent.
- An id that does not exist: `404`, "Email not found"
- Server switched off: no status code at all. send-one crashed with
  `httpx.ConnectError: [Errno 111] Connection refused`.

I got the first two right, but not the third: a status code is written by the
server, so a server that is off can't send one.

## Switching the server on while Mailroom is retrying (2026-12-24)

**Question:** The server is off when I run send-one, and comes on 2 seconds
later. What will Mailroom print, and how many emails will the server have from
that run?

**My prediction:**

- It prints: delivered
- Emails on the server: 1

**What really happened:**

- It printed status code 200, an id, and email status `delivered`
- Emails on the server: 1

I got both right. (Run against a small pretend server that started 2 seconds
late.) The tries were at about 0, 1 and 3 seconds: the first two found nobody
there, and the third one worked.

## Sending the whole plan: one by one, or 5 at once (2026-12-25)

**Question:** There are 24 emails, and each waits 0.3 seconds. How long does
the send take one by one, and how long with --at-once 5?

**My prediction:**

- One by one: 7.2 seconds
- At most 5 at once: 5 seconds

**What really happened:**

- One by one: 8.0 seconds (24 x 0.3 = 7.2 of waiting, plus the requests)
- At most 5 at once: 3.6 seconds (5 groups x 0.3 = 1.5 of waiting, plus about
  2 seconds of starting up)

The first was close, the second too high: 5 is how many go together, not how
many seconds. Then I predicted --at-once 12 correctly: 2 groups, 0.6 seconds
of waiting (worked out, not run).

## When the server does not answer the SDK (2026-12-25)

**Question:** If the server does not answer, will the SDK (Resend's own Python
package) try again? How long will it wait?

**My prediction:**

- Tries again: yes, 1 time
- How long it waits: 3 seconds

**What really happened:**

(Resend's Python package 2.61.2, against pretend servers on my own computer.)

- Tries again: no. It asked once, and never again.
- Server off: it gave up straight away, "Connection refused".
- Server on but silent: it waited 30 seconds, then "Read timed out".

Both were different from my prediction. The SDK leaves trying again to me, and
its 30 seconds is much longer than the 5 I use in Mailroom's send.
