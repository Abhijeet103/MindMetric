from unittest.mock import patch

from allauth.account.models import EmailAddress
from django.core import mail
from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse

from backend.apps.accounts.models import User
from backend.apps.pages.models import AudienceContact


class SignupVerificationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.url = reverse("account_signup")
        self.data = {"email": "waiting@example.org", "account_type": "student", "next": "/practice/prepgia/"}
        self.details = {"first_name": "Pat", "password1": "Test-this-3091", "password2": "Test-this-3091"}

    def test_verify_before_creating_account_even_on_another_device(self):
        self.assertContains(self.client.post(self.url, {**self.data, **self.details}), "Check your inbox")
        self.assertFalse(User.objects.filter(email=self.data["email"]).exists())
        self.assertFalse(AudienceContact.objects.filter(email=self.data["email"]).exists())
        self.assertNotIn("_auth_user_id", self.client.session)
        self.client.post(self.url, self.data)
        self.assertEqual(len(mail.outbox), 1)
        link = mail.outbox[0].body.splitlines()[2]
        preview = self.client.get(link)
        self.assertEqual(preview.status_code, 302)
        second = Client()
        finish = second.get(link).url
        self.assertContains(second.get(finish), "Email verified")
        self.assertContains(second.post(finish, {"first_name": "Pat"}), "required")
        response = second.post(finish, {**self.details, "email": "other@example.org", "account_type": "recruiter"})
        self.assertRedirects(response, self.data["next"], fetch_redirect_response=False)
        user = User.objects.get(email=self.data["email"])
        self.assertFalse(user.is_recruiter)
        self.assertTrue(EmailAddress.objects.get(user=user).verified)
        self.assertEqual(int(second.session["_auth_user_id"]), user.pk)
        self.assertEqual(self.client.get(link).status_code, 400)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_missing_expired_or_wrong_host(self):
        self.client.post(self.url, self.data)
        link = mail.outbox[0].body.splitlines()[2]
        self.assertEqual(self.client.get(link, HTTP_HOST="localhost").status_code, 400)
        cache.clear()
        self.assertEqual(self.client.get(link).status_code, 400)
        self.assertEqual(self.client.post(self.url + "?finish=1", self.data).status_code, 400)
        self.assertFalse(User.objects.filter(email=self.data["email"]).exists())

    @patch("backend.apps.accounts.signup.send_mail", return_value=0)
    def test_delivery_failure_allows_immediate_retry(self, delivery):
        for _ in range(2):
            self.assertContains(self.client.post(self.url, self.data), "send your verification link")
        self.assertEqual(delivery.call_count, 2)

    def test_two_tabs_cannot_mix_verified_addresses(self):
        self.client.post(self.url, self.data)
        first = self.client.get(mail.outbox[0].body.splitlines()[2]).url
        self.client.post(self.url, {**self.data, "email": "second@example.org"})
        second = self.client.get(mail.outbox[1].body.splitlines()[2]).url
        self.assertContains(self.client.post(first, self.details), "no longer valid")
        self.assertFalse(User.objects.filter(email="second@example.org").exists())
        self.assertContains(self.client.get(second), "second@example.org")
