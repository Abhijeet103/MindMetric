"""Institution-scoped research pilots and pseudonymous psychometric observations."""

import csv
import hashlib
import json
import secrets
import statistics
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from uuid import UUID

from django import forms
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache

from backend.apps.tenants.services import is_institution_tenant
from .battery_session import (
    advance_battery,
    battery_payload,
    finish_battery,
    mark_resume,
    research_breakdown,
)
from .models import CognitivePilot, CognitivePilotAttempt, CognitivePilotBenchmark
from .potential_v2 import DOMAINS, build_battery, scored_count
from .recruiter import request_data

CONSENT_VERSION = "pilot-v1"
BACKGROUND = {
    "age_band": ("18–24", "25–34", "35–44", "45–54", "55+"),
    "education": (
        "Secondary or less",
        "Vocational or apprenticeship",
        "Undergraduate",
        "Postgraduate",
    ),
    "language_comfort": ("Very comfortable", "Somewhat comfortable", "Less comfortable"),
    "device": ("Desktop or laptop", "Tablet", "Phone", "Other"),
    "presentation": ("Standard display", "Assistive technology or alternative presentation"),
}
BACKGROUND_LABELS = {
    "age_band": "Age range",
    "education": "Highest education level",
    "language_comfort": "Comfort with English instructions",
    "device": "Device used",
    "presentation": "Task presentation used",
}


class PilotForm(forms.ModelForm):
    form_code = forms.ChoiceField(
        choices=[
            ("v2-a", "Form A — common research form"),
            ("v2-b", "Form B — alternate research form"),
        ],
        label="Research form",
    )
    duration_minutes = forms.IntegerField(
        min_value=30,
        max_value=240,
        initial=65,
        help_text="Use a consistent duration within each research cohort.",
    )
    max_participants = forms.IntegerField(min_value=1, max_value=1000, initial=100)

    class Meta:
        model = CognitivePilot
        fields = (
            "title",
            "purpose",
            "study_contact",
            "study_reference",
            "duration_minutes",
            "max_participants",
        )
        labels = {
            "study_contact": "University research contact email",
            "study_reference": "Study or ethics reference (if applicable)",
        }
        widgets = {"purpose": forms.Textarea(attrs={"rows": 4})}


class BenchmarkForm(forms.Form):
    instrument = forms.CharField(
        max_length=100, help_text="Use the same instrument name and scoring scale for this group."
    )
    observations = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 5}),
        max_length=60000,
        label="Participant codes and benchmark scores",
        help_text="One pseudonymous participant code and numeric score per row, comma-separated. No names or email addresses.",
    )

    def clean_observations(self):
        rows = {}
        try:
            for row in csv.reader(self.cleaned_data["observations"].splitlines()):
                if not row or not any(cell.strip() for cell in row):
                    continue
                if len(row) != 2:
                    raise ValueError
                key = UUID(row[0].strip())
                score = Decimal(row[1].strip())
                if (
                    key in rows
                    or not score.is_finite()
                    or abs(score) >= Decimal("100000000")
                    or score.as_tuple().exponent < -4
                ):
                    raise ValueError
                rows[key] = score
        except (ValueError, InvalidOperation, csv.Error):
            raise forms.ValidationError(
                "Use unique participant UUIDs and finite numeric scores with up to four decimal places."
            )
        if not rows or len(rows) > 1000:
            raise forms.ValidationError("Provide between 1 and 1,000 rows.")
        return rows


def study_for(request, pilot_id):
    tenant = getattr(request, "tenant", None)
    if not is_institution_tenant(tenant) or not tenant.is_active:
        raise Http404
    return get_object_or_404(CognitivePilot, pk=pilot_id, tenant=tenant)


def browser_token(request, study, create=False):
    key = f"cognitive-pilot-{study.pk}"
    token = request.session.get(key)
    if not token and create:
        token = secrets.token_urlsafe(32)
        request.session[key] = token
    return hashlib.sha256(token.encode()).hexdigest() if token else None


def participant(request, study, lock=False):
    token = browser_token(request, study)
    if not token:
        return None
    qs = study.attempts.all()
    if lock:
        qs = qs.select_for_update()
    return qs.filter(browser_token_hash=token).first()


def expire_study(study):
    ids = study.attempts.filter(status="active", deadline_at__lte=timezone.now()).values_list(
        "pk", flat=True
    )
    for pk in ids:
        with transaction.atomic():
            attempt = CognitivePilotAttempt.objects.select_for_update().filter(pk=pk).first()
            if attempt and attempt.status == "active" and attempt.deadline_at <= timezone.now():
                finish_battery(attempt, "expired")


def participant_url(study):
    return reverse("pages:pilot-session", args=[study.pk])


def scored_items(study):
    return [
        (index, q)
        for index, q in enumerate(study.questions)
        if q["payload"]["metadata"]["kind"] != "lesson"
    ]


def correlation(a, b):
    if len(a) < 20 or len(set(a)) < 2 or len(set(b)) < 2:
        return None
    return round(statistics.correlation(a, b), 3)


def pilot_summary(study):
    # Restrict estimates to completed, fully answered forms. Report the coverage
    # explicitly so skipping/expiry cannot silently alter the analysis sample.
    expire_study(study)
    items = scored_items(study)
    attempts = list(study.attempts.all())
    completed = [a for a in attempts if a.status == "submitted" and len(a.answers) == len(items)]
    domain_rows = []
    item_rows = []
    complete_ids = {a.pk for a in completed}
    for domain, title in DOMAINS.items():
        subset = [(index, q) for index, q in items if q["section_type"] == domain]
        columns = []
        for index, q in subset:
            correct = str(q["correct_answer"]["answer"])
            columns.append([int(a.answers.get(str(index)) == correct) for a in completed])
        totals = [sum(row) for row in zip(*columns)]
        reliability = None
        if len(completed) >= 20 and len(set(totals)) > 1 and len(columns) > 1:
            k = len(columns)
            reliability = round(
                k
                / (k - 1)
                * (
                    1
                    - sum(statistics.variance(col) for col in columns) / statistics.variance(totals)
                ),
                3,
            )
        domain_rows.append(
            {
                "title": title,
                "n": len(completed),
                "items": len(subset),
                "mean": round(statistics.mean(totals), 2) if totals else None,
                "reliability": reliability,
            }
        )
        for (index, q), column in zip(subset, columns):
            answered = [a for a in attempts if str(index) in a.answers]
            correct = str(q["correct_answer"]["answer"])
            meta = q["payload"]["metadata"]
            item_rows.append(
                {
                    "domain": title,
                    "family": meta["subtype"],
                    "phase": meta.get("phase"),
                    "condition": meta.get("condition"),
                    "number": index + 1,
                    "answered": len(answered),
                    "complete_n": len(column),
                    "accuracy": round(statistics.mean(column) * 100, 1) if column else None,
                    "discrimination": correlation(
                        column, [total - v for total, v in zip(totals, column)]
                    ),
                    "all_correct": sum(a.answers[str(index)] == correct for a in answered),
                }
            )
    phases = defaultdict(list)
    for attempt in completed:
        for row in research_breakdown(attempt):
            phases[(row["domain"], row["group"])].append(row)
    breakdown = []
    for (domain, group), rows in phases.items():
        total = sum(row["total"] for row in rows)
        breakdown.append(
            {
                "domain": domain,
                "group": group,
                "n": len(rows),
                "accuracy": round(100 * sum(row["correct"] for row in rows) / total, 1),
                "timing_n": sum(row["timing_n"] for row in rows),
                "median_ms": (
                    round(
                        statistics.median(
                            [row["median_ms"] for row in rows if row["median_ms"] is not None]
                        )
                    )
                    if any(row["median_ms"] is not None for row in rows)
                    else None
                ),
            }
        )
    instruments = defaultdict(list)
    completed_map = {a.pk: a for a in completed}
    for observation in CognitivePilotBenchmark.objects.filter(attempt_id__in=complete_ids):
        instruments[observation.instrument].append(
            (completed_map[observation.attempt_id].score, float(observation.score))
        )
    benchmark_rows = [
        {
            "name": name,
            "n": len(pairs),
            "correlation": correlation([x for x, _ in pairs], [y for _, y in pairs]),
        }
        for name, pairs in sorted(instruments.items())
    ]
    return {
        "started": len(attempts),
        "submitted": sum(a.status == "submitted" for a in attempts),
        "complete_n": len(completed),
        "domain_rows": domain_rows,
        "item_rows": item_rows,
        "benchmark_rows": benchmark_rows,
        "breakdown": breakdown,
    }


@method_decorator(never_cache, name="dispatch")
class PilotManagerBase(LoginRequiredMixin, View):
    login_url = "/login/"

    def dispatch(self, request, *args, **kwargs):
        tenant = getattr(request, "tenant", None)
        if not is_institution_tenant(tenant) or not tenant.is_active:
            raise Http404
        if request.user.is_authenticated and not (
            request.user.is_superuser
            or (request.user.is_tenant_admin and request.user.tenant_id == tenant.pk)
        ):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)


class PilotListView(PilotManagerBase):
    def render_form(self, request, form, status=200):
        return render(
            request,
            "pages/business/pilots.html",
            {
                "page_title": "University research pilots | MindMetric",
                "organization_workspace": True,
                "studies": CognitivePilot.objects.filter(tenant=request.tenant),
                "form": form,
            },
            status=status,
        )

    def get(self, request):
        return self.render_form(request, PilotForm())

    def post(self, request):
        form = PilotForm(request.POST)
        if not form.is_valid():
            return self.render_form(request, form, 400)
        pilot = form.save(commit=False)
        pilot.tenant = request.tenant
        pilot.form_code = form.cleaned_data["form_code"]
        try:
            pilot.questions = build_battery("research-common:" + pilot.form_code)
        except ValueError:
            form.add_error(
                None, "The fixed research form could not be generated. Contact MindMetric support."
            )
            return self.render_form(request, form, 400)
        pilot.save()
        return redirect("pages:pilot-detail", pilot_id=pilot.pk)


class PilotDetailView(PilotManagerBase):
    def get(self, request, pilot_id):
        study = study_for(request, pilot_id)
        return render(
            request,
            "pages/business/pilot_detail.html",
            {
                "page_title": study.title,
                "organization_workspace": True,
                "study": study,
                "share_url": request.build_absolute_uri(
                    reverse("pages:pilot-invite", args=[study.pk])
                ),
                "benchmark_form": BenchmarkForm(),
                **pilot_summary(study),
            },
        )

    @transaction.atomic
    def post(self, request, pilot_id):
        study = study_for(request, pilot_id)
        study = CognitivePilot.objects.select_for_update().get(pk=study.pk)
        action = request.POST.get("action")
        if action in {"open", "close"}:
            study.is_open = action == "open"
            study.save(update_fields=["is_open"])
        elif action == "benchmarks":
            form = BenchmarkForm(request.POST)
            if form.is_valid():
                observations = form.cleaned_data["observations"]
                attempts = {
                    a.pk: a
                    for a in study.attempts.select_for_update().filter(
                        pk__in=observations, benchmark_consent=True, status="submitted"
                    )
                }
                if set(attempts) != set(observations):
                    messages.error(
                        request,
                        "Every participant must belong to this pilot, have submitted responses and consented to benchmark linkage. No observations were saved.",
                    )
                else:
                    for key, score in observations.items():
                        CognitivePilotBenchmark.objects.update_or_create(
                            attempt=attempts[key],
                            instrument=form.cleaned_data["instrument"],
                            defaults={"score": score},
                        )
                    messages.success(
                        request, f"Saved {len(observations)} consented benchmark observations."
                    )
            else:
                messages.error(
                    request, "Check the benchmark instrument and participant score rows."
                )
        else:
            raise Http404
        return redirect("pages:pilot-detail", pilot_id=pilot_id)


class PilotExportView(PilotManagerBase):
    def get(self, request, pilot_id):
        study = study_for(request, pilot_id)
        expire_study(study)
        response = HttpResponse(
            content_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="cognitive-pilot-{study.pk}.csv"'
            },
        )
        writer = csv.writer(response)
        if request.GET.get("kind") == "benchmarks":
            response["Content-Disposition"] = (
                f'attachment; filename="cognitive-pilot-benchmarks-{study.pk}.csv"'
            )
            writer.writerow(
                [
                    "participant_code",
                    "form_code",
                    "instrument",
                    "benchmark_score",
                    "battery_raw_score",
                ]
            )
            for row in CognitivePilotBenchmark.objects.filter(
                attempt__pilot=study, attempt__benchmark_consent=True
            ).select_related("attempt"):
                name = (
                    row.instrument
                    if not row.instrument.startswith(("=", "+", "-", "@", "\t", "\r"))
                    else "'" + row.instrument
                )
                writer.writerow(
                    [row.attempt_id, study.form_code, name, row.score, row.attempt.score]
                )
            return response
        writer.writerow(
            [
                "participant_code",
                "form_code",
                "form_sha256",
                "consent_version",
                "benchmark_consent",
                "status",
                "age_band",
                "education",
                "language_comfort",
                "device",
                "presentation",
                "duration_minutes",
                "item_id",
                "step_index",
                "domain",
                "family",
                "design_difficulty",
                "scored",
                "planned_exposure_seconds",
                "phase",
                "condition",
                "action",
                "answered",
                "selected_option_index",
                "correct",
                "response_ms_server",
                "response_ms_client",
                "study_ms_server",
                "interrupted",
                "study_interrupted",
                "resumed",
            ]
        )
        form_hash = hashlib.sha256(json.dumps(study.questions, sort_keys=True).encode()).hexdigest()
        for attempt in study.attempts.iterator():
            observations = {x["index"]: x for x in attempt.battery_state.get("observations", [])}
            for index, q in enumerate(study.questions):
                meta = q["payload"]["metadata"]
                obs = observations.get(index, {})
                answer = attempt.answers.get(str(index))
                answered = answer is not None
                writer.writerow(
                    [
                        attempt.pk,
                        study.form_code,
                        form_hash,
                        attempt.consent_version,
                        attempt.benchmark_consent,
                        attempt.status,
                        *[attempt.background.get(key, "") for key in BACKGROUND],
                        study.duration_minutes,
                        q["payload"]["question_id"],
                        index,
                        q["section_type"],
                        meta["subtype"],
                        q["difficulty"],
                        meta["kind"] != "lesson",
                        meta.get("exposure_seconds", 0),
                        meta.get("phase", ""),
                        meta.get("condition", ""),
                        obs.get("action", ""),
                        answered,
                        q["payload"]["options"].index(answer) if answered else "",
                        int(answer == str(q["correct_answer"]["answer"])) if answered else "",
                        obs.get("response_ms_server", ""),
                        obs.get("response_ms_client", ""),
                        obs.get("study_ms_server", ""),
                        obs.get("interrupted", ""),
                        obs.get("study_interrupted", ""),
                        obs.get("resumed", ""),
                    ]
                )
        return response


@method_decorator(never_cache, name="dispatch")
class PilotInviteView(View):
    def get(self, request, pilot_id):
        study = study_for(request, pilot_id)
        browser_token(request, study, create=True)
        attempt = participant(request, study)
        return render(
            request,
            "pages/business/pilot_invite.html",
            {
                "page_title": study.title,
                "study": study,
                "attempt": attempt,
                "question_total": scored_count(study.questions),
                "background_fields": [
                    {"key": key, "label": BACKGROUND_LABELS[key], "choices": values}
                    for key, values in BACKGROUND.items()
                ],
            },
        )

    @transaction.atomic
    def post(self, request, pilot_id):
        study = study_for(request, pilot_id)
        study = CognitivePilot.objects.select_for_update().get(pk=study.pk)
        try:
            data = request_data(request)
            if data.get("consent") is not True or data.get("adult") is not True:
                raise ValueError(
                    "Participation requires adult confirmation and voluntary research consent."
                )
            token = browser_token(request, study)
            if not token:
                raise ValueError("Open the pilot invitation page before starting.")
            attempt = participant(request, study, lock=True)
            if attempt:
                mark_resume(attempt)
                return JsonResponse(battery_payload(attempt, participant_url(study)))
            if not study.is_open or study.attempts.count() >= study.max_participants:
                raise ValueError("This pilot is closed to new participants.")
            background = data.get("background", {})
            if not isinstance(background, dict) or any(
                key not in BACKGROUND or value not in (*BACKGROUND[key], "")
                for key, value in background.items()
            ):
                raise ValueError("Select the offered optional background categories.")
            now = timezone.now()
            attempt = CognitivePilotAttempt.objects.create(
                pilot=study,
                browser_token_hash=token,
                consent_version=CONSENT_VERSION,
                background=background,
                benchmark_consent=data.get("benchmark_consent") is True,
                started_at=now,
                consented_at=now,
                deadline_at=now + timedelta(minutes=study.duration_minutes),
            )
            return JsonResponse(battery_payload(attempt, participant_url(study)), status=201)
        except ValueError as exc:
            return JsonResponse({"detail": str(exc)}, status=400)


@method_decorator(never_cache, name="dispatch")
class PilotSessionView(View):
    @transaction.atomic
    def post(self, request, pilot_id):
        study = study_for(request, pilot_id)
        attempt = participant(request, study, lock=True)
        if attempt is None:
            raise Http404
        try:
            return JsonResponse(
                advance_battery(attempt, request_data(request), participant_url(study))
            )
        except ValueError as exc:
            return JsonResponse({"detail": str(exc)}, status=400)


@method_decorator(never_cache, name="dispatch")
class PilotWithdrawView(View):
    @transaction.atomic
    def post(self, request, pilot_id):
        study = study_for(request, pilot_id)
        attempt = participant(request, study, lock=True)
        if attempt is None:
            raise Http404
        attempt.delete()
        request.session.pop(f"cognitive-pilot-{study.pk}", None)
        return render(
            request,
            "pages/business/pilot_withdrawn.html",
            {"page_title": "Research participation withdrawn", "study": study},
        )
