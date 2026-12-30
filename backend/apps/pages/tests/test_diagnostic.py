from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from backend.apps.assessments.models import Attempt
from backend.apps.billing.models import Subscription
from backend.apps.pages.analytics import record_payment_conversion
from backend.apps.pages.models import PaymentConversion, PreparationDiagnostic
from backend.apps.tenants.utils import get_default_tenant


class DiagnosticJourneyTests(TestCase):
    def start(self, assessment="prepgia"):
        response = self.client.post(reverse("pages:diagnostic-setup"), {
            "assessment_type": assessment,
            "due_date": (timezone.localdate() + timedelta(days=5)).isoformat(),
        })
        self.assertEqual(response.status_code, 302)
        return PreparationDiagnostic.objects.latest("started_at")

    def test_date_is_optional_for_a_week_of_practice(self):
        response = self.client.post(reverse("pages:diagnostic-setup"), {"assessment_type": "prepgia"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(PreparationDiagnostic.objects.get().due_date, timezone.localdate() + timedelta(days=7))

    def test_recruiter_login_does_not_claim_guest_practice(self):
        diagnostic = self.start()
        diagnostic.completed_at = timezone.now()
        diagnostic.save(update_fields=["completed_at"])
        recruiter = get_user_model().objects.create_user(email="hr@example.com", password="password123",
                                                        account_type="recruiter", tenant=get_default_tenant())
        response = self.client.post("/login/?as=recruiter", {"login": recruiter.email, "password": "password123"})
        self.assertRedirects(response, "/recruiter/", fetch_redirect_response=False)
        diagnostic.refresh_from_db()
        self.assertIsNone(diagnostic.user_id)

    def test_guest_completes_diagnostic_and_claims_plan(self):
        diagnostic = self.start()
        self.assertEqual(len(diagnostic.questions), 10)
        session_url = reverse("pages:diagnostic-session", args=[diagnostic.pk])
        plan_url = reverse("pages:diagnostic-plan", args=[diagnostic.pk])
        self.assertEqual(Client().get(session_url).status_code, 404)
        for index, question in enumerate(diagnostic.questions):
            page = self.client.get(session_url)
            self.assertEqual(page.status_code, 200)
            self.assertNotIn("correct_answer", page.context["question"])
            self.assertNotIn("explanation", page.context["question"])
            self.assertEqual(page.context["position"], index + 1)
            response = self.client.post(session_url, {"position": index + 1, "answer": question["correct_answer"]["answer"]})
            self.assertEqual(response.status_code, 302)
        plan = self.client.get(plan_url)
        self.assertEqual(plan.context["correct"], 10)
        self.assertEqual(len(plan.context["days"]), 5)
        self.assertEqual(Attempt.objects.count(), 0)
        self.assertContains(plan, "noindex,nofollow")
        day = plan.context["days"][0]["key"]
        self.client.post(plan_url, {"day": day})
        diagnostic.refresh_from_db()
        self.assertIn(day, diagnostic.completed_days)
        user = get_user_model().objects.create_user(email="learner@example.com", password="password123")
        self.client.force_login(user)
        self.assertEqual(self.client.get(plan_url).status_code, 200)
        diagnostic.refresh_from_db()
        self.assertEqual(diagnostic.user, user)
        self.assertContains(self.client.get(reverse("pages:dashboard")), plan_url)

    def test_replayed_answer_does_not_advance_twice_and_expiry_is_authoritative(self):
        diagnostic = self.start("ccat")
        url = reverse("pages:diagnostic-session", args=[diagnostic.pk])
        data = {"position": 1, "answer": diagnostic.questions[0]["correct_answer"]["answer"]}
        self.client.post(url, data)
        self.client.post(url, data)
        diagnostic.refresh_from_db()
        self.assertEqual(len(diagnostic.answers), 1)
        PreparationDiagnostic.objects.filter(pk=diagnostic.pk).update(started_at=timezone.now() - timedelta(minutes=6))
        response = self.client.post(url, {"position": 2, "answer": diagnostic.questions[1]["correct_answer"]["answer"]})
        self.assertRedirects(response, reverse("pages:diagnostic-plan", args=[diagnostic.pk]))
        diagnostic.refresh_from_db()
        self.assertEqual(len(diagnostic.answers), 1)
        self.assertIsNotNone(diagnostic.completed_at)

    def test_returning_guest_can_resume_existing_diagnostic(self):
        diagnostic = self.start()
        response = self.client.get(reverse("pages:diagnostic-setup"))
        self.assertContains(response, reverse("pages:diagnostic-session", args=[diagnostic.pk]))
        self.start()
        self.assertEqual(PreparationDiagnostic.objects.count(), 1)

    def test_admin_has_growth_summary(self):
        self.start()
        admin = get_user_model().objects.create_superuser(email="admin@example.com", password="password123")
        self.client.force_login(admin)
        response = self.client.get(reverse("admin:pages_preparationdiagnostic_changelist"))
        self.assertContains(response, "Product activity")
        self.assertContains(response, "Diagnostics started")

    def test_setup_and_sitemap_expose_public_entry_only(self):
        self.assertContains(self.client.get(reverse("pages:diagnostic-setup")), 'content="index,follow"')
        self.assertContains(self.client.get("/sitemap.xml"), "https://mindmetric.store/diagnostic/")
        self.assertContains(self.client.get(reverse("pages:assessment-practice", args=["prepgia"])), "/diagnostic/?assessment=prepgia")
        self.assertContains(self.client.get(reverse("pages:assessment-section-detail", args=["prepgia", "reasoning"])), "How to practise")
        self.assertEqual(self.client.post(reverse("pages:diagnostic-setup"), {"assessment_type": "bad", "due_date": "2000-01-01"}).status_code, 400)


class PaymentAnalyticsTests(TestCase):
    @override_settings(IS_PRODUCTION=True, GOOGLE_ANALYTICS_MEASUREMENT_ID="G-TEST1234")
    def test_only_confirmed_purchase_is_rendered_idempotently_for_owner(self):
        user = get_user_model().objects.create_user(email="buyer@example.com", password="password123")
        subscription = Subscription.objects.create(user=user, tenant=get_default_tenant(), provider="paypal", plan_code="monthly", status="active")
        record_payment_conversion(subscription, Decimal("4.99"), "GBP")
        record_payment_conversion(subscription, Decimal("4.99"), "GBP")
        self.assertEqual(PaymentConversion.objects.count(), 1)
        guest = self.client.get(reverse("pages:home"))
        self.assertEqual(guest.context["analytics_conversion_events"], [])
        self.client.force_login(user)
        page = self.client.get(reverse("pages:home"))
        events = page.context["analytics_conversion_events"]
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["name"], "purchase")
        self.assertEqual(events[0]["parameters"]["currency"], "GBP")
        self.assertEqual(events[0]["parameters"]["value"], 4.99)
        self.assertNotIn(user.email, str(events))
