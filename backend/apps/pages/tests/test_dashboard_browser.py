"""Run with DASHBOARD_BROWSER=webkit or chromium and Playwright installed."""
import json
import os
import unittest
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from backend.apps.assessments.models import Attempt, AttemptSection, SectionProgress
from backend.apps.tenants.utils import get_default_tenant


@unittest.skipUnless(os.getenv("DASHBOARD_BROWSER"), "Optional Playwright dashboard test")
class DashboardBrowserTests(TestCase):
    def test_see_scores_and_report_script_error(self):
        from playwright.sync_api import sync_playwright

        user = get_user_model().objects.create_user(email="test@example.com", password="test-pass-123")
        self.client.force_login(user)
        tenant = get_default_tenant()
        SectionProgress.objects.create(user=user, tenant=tenant, section_type="perceptual_speed", tests_taken=1)
        attempt = Attempt.objects.create(user=user, tenant=tenant, status="completed", mode="section",
                                         completed_at=timezone.now(), overall_adjusted_score=23)
        AttemptSection.objects.create(attempt=attempt, tenant=tenant, section_type="perceptual_speed",
                                      order_index=0, time_limit_seconds=120, adjusted_score=23)
        html = self.client.get("/dashboard/").content.replace(
            b"</body>",
            b"<script>window.addEventListener('simulate-failure', () => {"
            b"document.querySelector('#missing').hidden = true; });</script></body>",
        )
        static = Path(settings.ROOT_DIR) / "static"

        def serve(route):
            url = route.request.url
            if url.startswith("https://testserver/dashboard/"):
                route.fulfill(body=html, content_type="text/html")
            elif url.startswith("https://testserver/static/"):
                path = static / url.split("/static/")[1].split("?")[0]
                route.fulfill(path=path) if path.is_file() else route.abort()
            elif "cdn.jsdelivr.net/npm/chart.js@" in url:
                if os.getenv("CHART_JS_FILE"):
                    route.fulfill(path=os.environ["CHART_JS_FILE"], content_type="application/javascript")
                else:
                    route.continue_()
            else:
                route.abort()

        with sync_playwright() as playwright:
            browser = getattr(playwright, os.environ["DASHBOARD_BROWSER"]).launch()
            page = browser.new_page(viewport={"width": 1194, "height": 777})
            page.set_default_timeout(5000)
            page.route("**/*", serve)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto("https://testserver/dashboard/?token=private")
            page.click('[data-assessment-card="prepgia"]')
            self.assertFalse(errors)
            self.assertTrue(page.is_visible(".dashboard-chart-empty"))
            page.click('[data-chart-tab="perceptual_speed"]')
            self.assertTrue(page.is_visible("#score-chart"))
            values = "Chart.getChart('score-chart').data.datasets[0].data"
            self.assertEqual(page.evaluate(values), [23])
            page.click('[data-chart-metric="percentile"]')
            self.assertEqual(page.evaluate(values), page.evaluate(
                'JSON.parse(document.getElementById("dashboard-chart-data").textContent)'
                '.prepgia.perceptual_speed.map(point => point.percentile)'
            ))
            page.click('[data-chart-tab="full_test"]')
            self.assertTrue(page.is_visible(".dashboard-chart-empty"))
            self.assertFalse(errors)
            self.assertFalse(page.is_visible("[data-problem-toast]"))
            page.evaluate("""window.dispatchEvent(new ErrorEvent('error',
                {filename: 'https://testserver.invalid/app.js'}))""")
            self.assertFalse(page.is_visible("[data-problem-toast]"))
            page.evaluate("window.dispatchEvent(new Event('simulate-failure'))")
            page.click("[data-problem-report]")
            raw = page.input_value("[data-feedback-context]")
            self.assertNotIn("private", raw)
            context = json.loads(raw)
            self.assertEqual(context["exception"], "TypeError")
            self.assertEqual(context["script"], "inline")
            self.assertEqual(context["reason"], "null reference")
            self.assertGreater(context["line"], 0)
            self.assertEqual(page.input_value("[data-feedback-source]"), "/dashboard/")
            page.reload()
            page.evaluate("""window.dispatchEvent(new ErrorEvent('error', {
                filename: location.origin + '/static/js/site.abc.js?token=private',
                error: new ReferenceError('private'), message: 'private', lineno: 42, colno: 8
            }))""")
            page.click("[data-problem-report]")
            raw = page.input_value("[data-feedback-context]")
            self.assertNotIn("private", raw)
            context = json.loads(raw)
            self.assertEqual(context["exception"], "ReferenceError")
            self.assertEqual(context["script"], "site.abc.js")
            self.assertEqual((context["line"], context["column"]), (42, 8))
            browser.close()
