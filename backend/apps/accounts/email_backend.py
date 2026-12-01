"""Transactional email over HTTPS for hosts that block SMTP."""

from email.utils import parseaddr

import requests
from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend


class EmailBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        sent = 0
        with requests.Session() as session:
            for message in email_messages:
                if not message.recipients():
                    continue
                name, address = parseaddr(message.from_email or settings.DEFAULT_FROM_EMAIL)
                payload = {
                    "sender": {"name": name or "PIXEL", "email": address},
                    "to": [{"email": parseaddr(value)[1]} for value in message.to],
                    "subject": message.subject,
                    "textContent": message.body,
                }
                for field in ("cc", "bcc", "reply_to"):
                    values = getattr(message, field)
                    if values:
                        key = "replyTo" if field == "reply_to" else field
                        parsed = [{"email": parseaddr(value)[1]} for value in values]
                        payload[key] = parsed[0] if field == "reply_to" else parsed
                try:
                    if message.attachments:
                        raise ValueError("Attachments are not supported by the PIXEL email backend.")
                    response = session.post(
                        "https://api.brevo.com/v3/smtp/email",
                        headers={"api-key": settings.BREVO_API_KEY},
                        json=payload,
                        timeout=settings.EMAIL_TIMEOUT,
                    )
                    if response.status_code != 201:
                        raise RuntimeError("Email delivery failed. Please try again later.")
                except (requests.RequestException, RuntimeError, ValueError):
                    if not self.fail_silently:
                        # Provider responses may contain recipient data. Never include them.
                        raise RuntimeError("Email delivery failed. Please try again later.") from None
                else:
                    sent += 1
        return sent
