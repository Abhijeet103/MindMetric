import json
from collections import Counter
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from backend.apps.assessments.config import ASSESSMENT_CONFIG
from backend.apps.billing.recruiter_credits import grant_welcome_credits
from backend.apps.pages.models import (
    CognitivePilot,
    CognitivePilotAttempt,
    CognitivePilotBenchmark,
    RecruiterAssessment,
    RecruiterSubmission,
)
from backend.apps.pages.potential_v2 import DOMAINS, build_battery, scored_count
from backend.apps.pages.pilots import pilot_summary
from backend.apps.tenants.models import Tenant

User = get_user_model()


def post_json(client, path, data, host):
    return client.post(path, json.dumps(data), content_type="application/json", HTTP_HOST=host)


def complete_form(client, host, attempt, url, testcase):
    """Exercise every real endpoint transition, including memory exposure gating."""
    model = type(attempt)
    state = None
    for index, q in enumerate(attempt.questions):
        kind = q["payload"]["metadata"]["kind"]
        if kind == "memory":
            response = post_json(client, url, {"action": "refresh"}, host)
            testcase.assertEqual(response.json()["step"]["phase"], "study")
            testcase.assertNotIn("options", response.json()["step"])
            early = post_json(
                client,
                url,
                {"action": "answer", "index": index, "answer": q["correct_answer"]["answer"]},
                host,
            )
            testcase.assertEqual(early.status_code, 400)
            attempt.refresh_from_db()
            payload = attempt.battery_state.copy()
            payload["issued_at"] = (timezone.now() - timedelta(seconds=30)).isoformat()
            model.objects.filter(pk=attempt.pk).update(battery_state=payload)
            response = post_json(
                client, url, {"action": "refresh", "index": index, "interrupted": True}, host
            )
            testcase.assertEqual(response.json()["step"]["phase"], "answer")
            testcase.assertNotIn("study", response.json()["step"])
        action = "continue" if kind == "lesson" else "answer"
        response = post_json(
            client,
            url,
            {
                "action": action,
                "index": index,
                "answer": q["correct_answer"]["answer"],
                "response_ms": 1200,
            },
            host,
        )
        testcase.assertEqual(response.status_code, 200, response.content)
        state = response.json()
        testcase.assertNotIn("questions", state)
        testcase.assertNotIn("correct_answer", json.dumps(state))
        if index == 0:
            duplicate = post_json(
                client, url, {"action": "answer", "index": index, "answer": "tamper"}, host
            )
            testcase.assertEqual(duplicate.status_code, 200)
            testcase.assertEqual(duplicate.json()["step"]["index"], 1)
    attempt.refresh_from_db()
    testcase.assertEqual(state["status"], "submitted")
    testcase.assertEqual(attempt.score, 64)
    testcase.assertEqual(len(attempt.section_scores), 8)
    testcase.assertEqual(len(attempt.battery_state["observations"]), 65)
    testcase.assertTrue(
        any(obs.get("study_interrupted") for obs in attempt.battery_state["observations"])
    )


class BatteryGenerationTests(TestCase):
    def test_versioned_forms_have_distinct_valid_answers_and_balanced_domains(self):
        for seed in range(25):
            steps = build_battery(str(seed))
            self.assertEqual(steps, build_battery(str(seed)))
            self.assertEqual(scored_count(steps), 64)
            graded = [q for q in steps if q["payload"]["metadata"]["kind"] != "lesson"]
            self.assertEqual(
                Counter(q["section_type"] for q in graded), {key: 8 for key in DOMAINS}
            )
            self.assertEqual(len({q["payload"]["question_id"] for q in steps}), 65)
            for q in graded:
                self.assertEqual(len(set(q["payload"]["options"])), 4)
                self.assertIn(q["correct_answer"]["answer"], q["payload"]["options"])
                if q["section_type"] == "cognitive_flexibility":
                    prompt = q["payload"]["prompt"]
                    attribute = "shape" if prompt["question"].startswith("SHAPE") else "filled"
                    ref = prompt["stimulus"][0]["marks"][0][attribute]
                    matches = [
                        v["value"]
                        for v in q["payload"]["option_visuals"]
                        if v["marks"][0][attribute] == ref
                    ]
                    self.assertEqual(matches, [q["correct_answer"]["answer"]])
            phases = Counter(
                q["payload"]["metadata"]["phase"]
                for q in graded
                if q["section_type"] == "learning_ability"
            )
            self.assertEqual(phases, {"baseline": 2, "near_transfer": 3, "far_transfer": 3})
            self.assertEqual(
                Counter(
                    q["payload"]["metadata"]["condition"]
                    for q in graded
                    if q["section_type"] == "cognitive_flexibility"
                ),
                {"initial": 1, "repeat": 3, "switch": 4},
            )


class BatteryRecruiterTests(TestCase):
    def test_new_form_creation_and_sequential_candidate_flow(self):
        tenant = Tenant.objects.create(
            name="Battery platform",
            slug="battery-platform",
            primary_domain="battery.example.com",
            tenant_type="platform",
            allowed_assessments=list(ASSESSMENT_CONFIG),
        )
        host = tenant.primary_domain
        owner = User.objects.create_user(
            email="battery-owner@example.com",
            password="password",
            tenant=tenant,
            account_type="recruiter",
        )
        candidate = User.objects.create_user(
            email="battery-candidate@example.com", password="password", tenant=tenant
        )
        grant_welcome_credits(owner)
        self.client.force_login(owner)
        create = reverse("pages:recruiter-potential-create")
        self.assertContains(self.client.get(create, HTTP_HOST=host), "64 questions")
        response = self.client.post(
            create,
            {
                "title": "Pilot hiring form",
                "organization": "Test",
                "duration_minutes": 65,
                "open_days": 7,
                "max_candidates": 10,
            },
            HTTP_HOST=host,
        )
        self.assertEqual(response.status_code, 302, response.content)
        assessment = RecruiterAssessment.objects.get(recruiter=owner)
        self.assertEqual(assessment.battery_version, 2)
        self.assertFalse(assessment.monitor_focus)
        self.client.force_login(candidate)
        invite = reverse("pages:recruiter-invite", args=[assessment.share_token])
        self.assertContains(self.client.get(invite, HTTP_HOST=host), "What to expect")
        response = post_json(
            self.client,
            reverse("pages:recruiter-candidate-start", args=[assessment.share_token]),
            {"consent": True},
            host,
        )
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertNotIn("questions", body)
        attempt = RecruiterSubmission.objects.get(pk=body["id"])
        self.assertEqual(attempt.total_questions, 64)
        self.assertEqual(
            post_json(
                self.client, body["url"], {"action": "answer", "index": 1, "answer": "A"}, host
            ).status_code,
            400,
        )
        complete_form(self.client, host, attempt, body["url"], self)
        self.client.force_login(owner)
        self.assertContains(
            self.client.get(reverse("pages:recruiter-result", args=[attempt.pk]), HTTP_HOST=host),
            "Experimental task breakdown",
        )


class UniversityPilotTests(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(
            name="Research University",
            slug="research-uni",
            subdomain_prefix="research-uni",
            enrollment_mode="code_required",
            default_plan_code="weekly",
        )
        self.other = Tenant.objects.create(
            name="Other University",
            slug="other-uni",
            subdomain_prefix="other-uni",
            enrollment_mode="code_required",
            default_plan_code="weekly",
        )
        self.host = self.tenant.primary_domain
        self.manager = User.objects.create_user(
            email="researcher@example.com",
            password="password",
            tenant=self.tenant,
            is_tenant_admin=True,
        )
        self.client.force_login(self.manager)

    def test_consent_scoped_study_export_analysis_benchmark_and_withdrawal(self):
        response = self.client.post(
            reverse("pages:pilot-list"),
            {
                "title": "Research pilot",
                "purpose": "Voluntary cognitive study",
                "study_contact": "research@example.com",
                "form_code": "v2-a",
                "duration_minutes": 65,
                "max_participants": 10,
            },
            HTTP_HOST=self.host,
        )
        self.assertEqual(response.status_code, 302, response.content)
        study = CognitivePilot.objects.get()
        self.assertEqual(study.form_code, "v2-a")
        guest = Client()
        invite = reverse("pages:pilot-invite", args=[study.pk])
        url = reverse("pages:pilot-session", args=[study.pk])
        detail = reverse("pages:pilot-detail", args=[study.pk])
        export = reverse("pages:pilot-export", args=[study.pk])
        self.assertContains(
            guest.get(invite, HTTP_HOST=self.host), "Voluntary university research study"
        )
        self.assertEqual(
            post_json(guest, invite, {"consent": True, "adult": False}, self.host).status_code, 400
        )
        self.assertFalse(study.attempts.exists())
        data = {
            "consent": True,
            "adult": True,
            "benchmark_consent": True,
            "background": {"education": "Undergraduate", "device": "Desktop or laptop"},
        }
        response = post_json(guest, invite, data, self.host)
        self.assertEqual(response.status_code, 201, response.content)
        attempt = CognitivePilotAttempt.objects.get()
        self.assertEqual(post_json(guest, invite, data, self.host).json()["id"], str(attempt.pk))
        self.assertEqual(study.attempts.count(), 1)
        self.assertEqual(
            post_json(Client(), url, {"action": "refresh"}, self.host).status_code, 404
        )
        self.assertEqual(guest.get(invite, HTTP_HOST=self.other.primary_domain).status_code, 404)
        self.assertEqual(guest.get(export, HTTP_HOST=self.host).status_code, 302)
        complete_form(guest, self.host, attempt, url, self)
        self.assertEqual(pilot_summary(study)["complete_n"], 1)
        benchmark = self.client.post(
            detail,
            {
                "action": "benchmarks",
                "instrument": "External benchmark A",
                "observations": f"{attempt.pk}, 25.5",
            },
            HTTP_HOST=self.host,
        )
        self.assertEqual(benchmark.status_code, 302)
        self.assertTrue(CognitivePilotBenchmark.objects.filter(attempt=attempt).exists())
        response = self.client.get(export, HTTP_HOST=self.host)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "selected_option_index")
        self.assertContains(response, "near_transfer")
        self.assertContains(response, "study_interrupted")
        self.assertNotContains(response, self.manager.email)
        self.assertEqual(len(response.content.decode().splitlines()), 66)
        self.assertContains(response, "worked_lesson")
        self.assertContains(response, "planned_exposure_seconds")
        self.assertContains(
            self.client.get(export + "?kind=benchmarks", HTTP_HOST=self.host),
            "External benchmark A",
        )
        self.assertContains(
            self.client.get(detail, HTTP_HOST=self.host), "Exploratory domain statistics"
        )
        other = User.objects.create_user(
            email="other-researcher@example.com",
            password="password",
            tenant=self.other,
            is_tenant_admin=True,
        )
        other_client = Client()
        other_client.force_login(other)
        self.assertEqual(
            other_client.get(export, HTTP_HOST=self.other.primary_domain).status_code, 404
        )
        response = guest.post(reverse("pages:pilot-withdraw", args=[study.pk]), HTTP_HOST=self.host)
        self.assertContains(response, "Research participation withdrawn")
        self.assertFalse(CognitivePilotAttempt.objects.filter(pk=attempt.pk).exists())
        self.assertFalse(CognitivePilotBenchmark.objects.filter(attempt_id=attempt.pk).exists())

    def test_exploratory_statistics_and_nonconsenting_benchmark_rejection(self):
        study = CognitivePilot.objects.create(
            tenant=self.tenant,
            title="Statistics",
            purpose="Methods pilot",
            study_contact="research@example.com",
            questions=build_battery("research-common:v2-a"),
        )
        now = timezone.now()
        from backend.apps.pages.pilots import scored_items
        from backend.apps.pages.battery_session import finish_battery

        attempts = []
        # A mathematically perfect synthetic split checks the estimator, never human validity.
        for number in range(20):
            answers = {}
            for index, question in scored_items(study):
                correct = question["correct_answer"]["answer"]
                answers[str(index)] = (
                    correct
                    if number < 10
                    else next(
                        option for option in question["payload"]["options"] if option != correct
                    )
                )
            attempt = CognitivePilotAttempt.objects.create(
                pilot=study,
                browser_token_hash=f"synthetic-{number}",
                answers=answers,
                benchmark_consent=number != 19,
                deadline_at=now + timedelta(minutes=65),
            )
            finish_battery(attempt, "submitted")
            attempts.append(attempt)
            if attempt.benchmark_consent:
                CognitivePilotBenchmark.objects.create(
                    attempt=attempt, instrument="Benchmark", score=attempt.score + 10
                )
        summary = pilot_summary(study)
        self.assertEqual(summary["complete_n"], 20)
        self.assertEqual({d["reliability"] for d in summary["domain_rows"]}, {1.0})
        self.assertEqual({i["accuracy"] for i in summary["item_rows"]}, {50.0})
        self.assertEqual({i["discrimination"] for i in summary["item_rows"]}, {1.0})
        self.assertIsNone(summary["benchmark_rows"][0]["correlation"])
        detail = reverse("pages:pilot-detail", args=[study.pk])
        response = self.client.post(
            detail,
            {
                "action": "benchmarks",
                "instrument": "Benchmark",
                "observations": f"{attempts[-1].pk}, 100",
            },
            HTTP_HOST=self.host,
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(CognitivePilotBenchmark.objects.filter(attempt=attempts[-1]).exists())
