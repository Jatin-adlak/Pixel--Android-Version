from unittest.mock import Mock, patch

import requests
from django.core.mail import EmailMessage
from django.test import SimpleTestCase, override_settings

from apps.accounts.email_backend import EmailBackend


@override_settings(BREVO_API_KEY="disposable-test-value", EMAIL_TIMEOUT=10)
class EmailDeliveryTests(SimpleTestCase):
    @patch("apps.accounts.email_backend.requests.Session")
    def test_sends_verification_message_over_fixed_https_endpoint(self, factory):
        session = factory.return_value.__enter__.return_value
        session.post.return_value = Mock(status_code=201)
        message = EmailMessage("Verify", "Verification link", "PIXEL <sender@sait.ac.in>",
                               ["member@sait.ac.in"])
        self.assertEqual(EmailBackend().send_messages([message]), 1)
        args, kwargs = session.post.call_args
        self.assertEqual(args, ("https://api.brevo.com/v3/smtp/email",))
        self.assertEqual(kwargs["json"]["to"], [{"email": "member@sait.ac.in"}])
        self.assertEqual(kwargs["timeout"], 10)

    @patch("apps.accounts.email_backend.requests.Session")
    def test_provider_failure_does_not_expose_response_or_credentials(self, factory):
        session = factory.return_value.__enter__.return_value
        session.post.side_effect = requests.Timeout("sensitive provider response")
        message = EmailMessage("Verify", "link", to=["member@sait.ac.in"])
        with self.assertRaisesRegex(RuntimeError, "^Email delivery failed") as error:
            EmailBackend().send_messages([message])
        self.assertNotIn("sensitive", str(error.exception))
        self.assertEqual(EmailBackend(fail_silently=True).send_messages([message]), 0)
