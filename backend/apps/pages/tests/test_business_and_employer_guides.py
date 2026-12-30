from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from backend.apps.pages.employer_guides import draft_from_research
from backend.apps.pages.models import EmployerPreparationGuide, HiringResearch, SaleInquiry
from backend.apps.tenants.models import Tenant, TenantEnrollmentCode, TenantStudentInvite, TenantMembership, TenantUser
from backend.apps.tenants.utils import get_default_tenant

User = get_user_model()


class EmployerGuideTests(TestCase):
    def test_seeded_index_detail_and_discovery_links(self):
        for seeded in EmployerPreparationGuide.objects.filter(is_published=True):
            seeded.full_clean()
        guide = EmployerPreparationGuide.objects.get(slug="pwc")
        path = reverse("pages:employer-guide", args=[guide.slug])
        response = self.client.get(path)
        self.assertContains(response, "PwC assessment and interview preparation")
        self.assertContains(response, "index,follow")
        self.assertContains(response, "https://www.pwc.co.uk/careers/early-careers/applying/assessment-selection-process.html")
        self.assertContains(response, reverse("pages:assessment-practice", args=["shl_verify"]))
        for url in ("/", "/companies/", "/employers/", "/sitemap.xml"):
            self.assertContains(self.client.get(url), path)
        guide.is_published = False
        guide.save(update_fields=["is_published"])
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertNotContains(self.client.get("/sitemap.xml"), path)

    def test_completed_research_import_stays_draft_until_editor_review(self):
        job = HiringResearch.objects.create(cache_key="fixture-employer-guide", tenant=get_default_tenant(), company="Example Employer", role="Graduate", status="completed", expires_at=timezone.now()+timedelta(days=1), report={
            "stages": [{"title":"Recruitment", "detail":"A sourced hiring stage", "evidence":"employer", "sources":[{"url":"https://example.com/careers", "title":"Careers"}]}],
            "practice":[{"key":"ccat", "reason":"Reasoning drills"}], "plan":[{"tasks":["Review instructions"]}]
        })
        guide, created = draft_from_research(job)
        self.assertTrue(created)
        self.assertFalse(guide.is_published)
        self.assertEqual(self.client.get(reverse("pages:employer-guide", args=[guide.slug])).status_code, 404)
        guide.is_published = True
        with self.assertRaises(ValidationError):
            guide.full_clean()
        guide.verified_on = timezone.localdate()
        guide.full_clean()
        guide.save()
        self.assertContains(self.client.get(reverse("pages:employer-guide", args=[guide.slug])), "A sourced hiring stage")
        self.assertFalse(draft_from_research(job)[1])


class BusinessPagesTests(TestCase):
    def test_business_marketing_pages_have_distinct_navigation_and_sitemap(self):
        for path in ("/business/", "/business/recruiting/", "/business/universities/", "/business/training-providers/"):
            response = self.client.get(path)
            self.assertContains(response, 'class="business-site"')
            self.assertContains(response, "index,follow")
            self.assertContains(response, "Candidate practice")
            self.assertContains(self.client.get("/sitemap.xml"), path)
        university = self.client.get("/business/universities/")
        self.assertContains(university, "https://demo.mindmetric.store/")
        self.assertNotContains(university, "?as=recruiter")
        self.assertNotContains(university, "/business/recruiting/")
        recruiting = self.client.get("/business/recruiting/")
        self.assertNotContains(recruiting, "/business/universities/")
        self.assertNotContains(recruiting, "Sign in to view practice history")

    @patch("backend.apps.pages.business.send_sale_inquiry_notification")
    def test_workspace_request_is_saved_for_provisioning(self, notification):
        response = self.client.post("/business/request/", {
            "full_name":"Dr Test", "email":"career@example.com", "organization":"Example University", "team_size":"250", "message":"Campus placement practice", "solution":"universities", "preferred_subdomain":"example-uni"
        })
        self.assertRedirects(response, "/business/request/received/")
        inquiry = SaleInquiry.objects.get(email="career@example.com")
        self.assertEqual(inquiry.source_page, "business_universities")
        self.assertIn("example-uni", inquiry.message)
        notification.assert_called_once()
        admin = User.objects.create_superuser(email="admin@example.com", password="password")
        self.client.force_login(admin)
        response = self.client.get(reverse("admin:pages_saleinquiry_change", args=[inquiry.pk]))
        self.assertContains(response, "Create organization portal")
        self.assertContains(response, "Example University")
        response = self.client.get(reverse("admin:tenants_tenant_create"), {"name": inquiry.organization})
        self.assertEqual(response.context["form"].initial["subdomain_prefix"], "example-university")


class InstitutionWorkspaceTests(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(name="Example College", slug="example-college", subdomain_prefix="example-college", enrollment_mode="code_required", default_plan_code="weekly", allowed_assessments=["prepgia"])
        self.other = Tenant.objects.create(name="Other College", slug="other-college", subdomain_prefix="other-college", enrollment_mode="code_required", default_plan_code="weekly", allowed_assessments=["prepgia"])
        self.manager = User.objects.create_user(email="teacher@example.com", password="password", tenant=self.tenant, is_tenant_admin=True)
        self.host = {"HTTP_HOST": self.tenant.primary_domain}
        self.path = reverse("pages:institution-workspace")
        self.client.force_login(self.manager)

    def test_recruiter_cannot_join_an_institution_as_a_learner(self):
        recruiter = User.objects.create_user(email="hr@example.com", password="password123",
                                             account_type="recruiter", tenant=get_default_tenant())
        client = Client()
        response = client.post("/login/", {"login": recruiter.email, "password": "password123"},
                               follow=True, **self.host)
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("_auth_user_id", client.session)
        self.assertFalse(TenantUser.objects.filter(identity=recruiter, tenant=self.tenant).exists())
        self.assertFalse(TenantMembership.objects.filter(user=recruiter).exists())

    def test_university_manager_navigation_is_isolated(self):
        page = self.client.get(self.path, **self.host)
        self.assertContains(page, "Research pilots")
        for text in ('href="/practice/"', "Recruiting", "No active subscription", 'href="/pricing/"'):
            self.assertNotContains(page, text)
        for path in ("/", "/recruiter/", "/practice/", "/dashboard/"):
            self.assertRedirects(self.client.get(path, **self.host), self.path, fetch_redirect_response=False)
        self.client.logout()
        login = self.client.get("/login/", {"next": self.path}, **self.host)
        self.assertContains(login, "University sign in")
        self.assertNotContains(login, "Recruiter sign in")

    def test_admin_invites_learner_and_creates_code_with_tenant_scope(self):
        self.assertContains(self.client.get(self.path, **self.host), "Example College")
        self.assertEqual(self.client.post(self.path, {"action":"invite", "students":"learner@example.com, Learner"}, **self.host).status_code, 302)
        invite = TenantStudentInvite.objects.get(email="learner@example.com")
        self.assertEqual(invite.tenant, self.tenant)
        self.assertEqual(self.client.post(self.path, {"action":"code", "label":"Class A", "max_uses":5}, **self.host).status_code, 302)
        code = TenantEnrollmentCode.objects.get(tenant=self.tenant)
        self.assertEqual(code.max_uses, 5)
        different = TenantEnrollmentCode.objects.create(tenant=self.other, label="Other", code_hash="hash", code_prefix="other")
        self.client.post(self.path, {"action":"disable_code", "code_id":different.pk}, **self.host)
        different.refresh_from_db()
        self.assertTrue(different.is_active)
        learner = User.objects.create_user(email="learner@example.com", password="password", tenant=get_default_tenant())
        client = Client()
        client.force_login(learner)
        self.assertEqual(client.get("/practice/", **self.host).status_code, 200)
        self.assertTrue(TenantMembership.objects.get(tenant=self.tenant, user=learner).is_active)
        self.assertEqual(client.get(self.path, **self.host).status_code, 403)

    def test_institution_cannot_enable_unconfigured_access(self):
        self.tenant.default_plan_code = None
        self.tenant.save(update_fields=["default_plan_code"])
        self.client.post(self.path, {"action":"invite", "students":"learner@example.com"}, **self.host)
        self.assertFalse(TenantStudentInvite.objects.filter(tenant=self.tenant).exists())
