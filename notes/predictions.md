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
