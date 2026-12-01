from django.test import TestCase


class VerificationPageTests(TestCase):
    def test_email_link_is_served_without_exposing_query_token_in_html(self):
        response = self.client.get("/auth/verify", {"token": "private-example-token"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Verify your college email.")
        self.assertNotContains(response, "private-example-token")
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertEqual(response["Referrer-Policy"], "no-referrer")
        self.assertIn("frame-ancestors 'none'", response["Content-Security-Policy"])

    def test_page_is_get_only_and_cannot_bypass_verification_api(self):
        response = self.client.post("/auth/verify", {"password": "arbitrary"})
        self.assertEqual(response.status_code, 405)
