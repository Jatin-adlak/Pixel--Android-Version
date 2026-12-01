from django.conf import settings
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import User


class SecurityInputTests(TestCase):
    def setUp(self):
        self.member = User.objects.create_user(
            "security-test@sait.ac.in",
            "Disposable-test-password-347!",
            username="security_test",
            email_verified=True,
            profile_completed=True,
        )
        self.client = APIClient()

    def test_sql_payload_does_not_bypass_login(self):
        response = self.client.post(
            "/api/v1/auth/login/",
            {
                "identifier": "' OR 1=1 --",
                "password": "incorrect-password",
                "client": "native",
                "privacy_accepted": True,
                "terms_accepted": True,
                "privacy_version": settings.PRIVACY_VERSION,
                "terms_version": settings.TERMS_VERSION,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 401)
        self.assertNotIn("access", response.data)

    def test_sql_search_payload_is_treated_as_data(self):
        self.client.force_authenticate(self.member)
        response = self.client.get("/api/v1/events/", {"q": "'; DROP TABLE accounts_user; --"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(User.objects.filter(pk=self.member.pk).exists())

    def test_forged_role_header_does_not_grant_admin_access(self):
        self.client.force_authenticate(self.member)
        response = self.client.get(
            "/api/v1/management/members/", HTTP_X_ROLE="Administrator"
        )
        self.assertEqual(response.status_code, 403)
