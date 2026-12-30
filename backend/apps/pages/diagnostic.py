"""Five-minute diagnostic and date-based preparation plan."""
from dataclasses import asdict
from datetime import timedelta
from math import ceil
from uuid import uuid4

from django import forms
from django.db import transaction
from django.db.models import Q
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.decorators.cache import never_cache
from django.utils.decorators import method_decorator

from backend.apps.assessments.config import get_assessment_config, get_module_meta
from backend.apps.assessments.services import _serialize_generated_question_for_player
from backend.apps.tenants.services import tenant_allows_assessment
from prepgia.generators import generate_question

from .analytics import queue_conversion
from .models import PreparationDiagnostic

SUPPORTED_ASSESSMENTS = ("prepgia", "ccat", "shl_verify", "watson_glaser")
DURATION_SECONDS = 300
QUESTIONS_PER_MODULE = 2
SESSION_KEY = "preparation_diagnostics"


def available_assessments(request):
    from .views import _build_practice_assessment_cards
    return [card for card in _build_practice_assessment_cards(request)
            if card["key"] in SUPPORTED_ASSESSMENTS and card.get("can_open")]


def _allowed(request, assessment_type):
    return request.tenant is not None and assessment_type in SUPPORTED_ASSESSMENTS and tenant_allows_assessment(request.tenant, assessment_type)


class DiagnosticSetupForm(forms.Form):
    assessment_type = forms.ChoiceField(label="Assessment")
    due_date = forms.DateField(required=False, label="Assessment date (optional, defaults to a week from today)", widget=forms.DateInput(attrs={"type": "date"}))

    def __init__(self, *args, request, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["assessment_type"].choices = [(card["key"], card["title"]) for card in available_assessments(request)]
        self.fields["due_date"].widget.attrs["min"] = timezone.localdate().isoformat()

    def clean_due_date(self):
        due_date = self.cleaned_data["due_date"] or timezone.localdate() + timedelta(days=7)
        if not timezone.localdate() <= due_date <= timezone.localdate() + timedelta(days=365):
            raise forms.ValidationError("Choose a date within the next year.")
        return due_date


def _available_diagnostics(request):
    session_ids = request.session.get(SESSION_KEY, [])
    ownership = Q(pk__in=session_ids, user__isnull=True)
    if request.user.is_authenticated:
        ownership |= Q(user=request.user)
    return PreparationDiagnostic.objects.filter(ownership, tenant=request.tenant,
                                                assessment_type__in=[card["key"] for card in available_assessments(request)])


def _remember(request, diagnostic):
    ids = request.session.get(SESSION_KEY, [])
    request.session[SESSION_KEY] = [*ids[-9:], str(diagnostic.pk)]


def claim_guest_diagnostics(request, user):
    ids = request.session.get(SESSION_KEY, [])
    if ids and getattr(request, "tenant", None) is not None:
        PreparationDiagnostic.objects.filter(pk__in=ids, tenant=request.tenant, user__isnull=True, completed_at__isnull=False).update(user=user)


def _owned(request, diagnostic_id):
    diagnostic = PreparationDiagnostic.objects.select_for_update().filter(pk=diagnostic_id, tenant=request.tenant).first()
    if not diagnostic or not _allowed(request, diagnostic.assessment_type):
        raise Http404
    if diagnostic.user_id:
        if not request.user.is_authenticated or diagnostic.user_id != request.user.pk:
            raise Http404
    elif str(diagnostic.pk) not in request.session.get(SESSION_KEY, []):
        raise Http404
    elif request.user.is_authenticated:
        diagnostic.user = request.user
        diagnostic.save(update_fields=["user"])
    return diagnostic


def _remaining(diagnostic):
    return max(0, ceil(DURATION_SECONDS - (timezone.now() - diagnostic.started_at).total_seconds()))


def _complete(request, diagnostic):
    if diagnostic.completed_at is None:
        diagnostic.completed_at = timezone.now()
        diagnostic.save(update_fields=["answers", "completed_at"])
        event_name = "diagnostic_complete" if any(answer is not None for answer in diagnostic.answers) else "diagnostic_abandoned"
        queue_conversion(request, event_name, assessment_type=diagnostic.assessment_type,
                         event_id=f"diagnostic-complete-{diagnostic.pk}")


def _scores(diagnostic):
    scores = {}
    for index, question in enumerate(diagnostic.questions):
        module = question["section_type"]
        score = scores.setdefault(module, {"key": module, "title": get_module_meta(module)["title"],
                                           "total": 0, "correct": 0, "answered": 0})
        score["total"] += 1
        answer = diagnostic.answers[index] if index < len(diagnostic.answers) else None
        if answer is not None:
            score["answered"] += 1
            score["correct"] += int(str(answer) == str(question["correct_answer"]["answer"]))
    if diagnostic.user_id and diagnostic.completed_at:
        from backend.apps.assessments.models import AttemptSection, AttemptStatus
        recent = AttemptSection.objects.filter(attempt__user=diagnostic.user, attempt__tenant=diagnostic.tenant,
                    attempt__assessment_type=diagnostic.assessment_type, attempt__status=AttemptStatus.COMPLETED,
                    attempt__completed_at__gt=diagnostic.completed_at).order_by("-attempt__completed_at")
        for section in recent:
            score = scores.get(section.section_type)
            if score and "latest" not in score and section.question_count:
                score["latest"] = {"correct": section.correct_answers_count, "total": section.question_count}
    return sorted(scores.values(), key=lambda score: (score["correct"] / score["total"], score["answered"]))


def _plan(diagnostic, scores):
    start = timezone.localtime(diagnostic.completed_at).date()
    if diagnostic.due_date < timezone.localdate():
        return []
    total_days = max(1, (diagnostic.due_date - start).days)
    # Prioritize weaker skills, then finish with a full simulation and light review.
    start_day = max(0, (timezone.localdate() - start).days)
    start_day = min(start_day, total_days - 1)
    days = []
    for index in range(max(0, start_day - 7), min(total_days, start_day + 14)):
        day = start + timedelta(days=index)
        module = scores[index % len(scores)]
        if index == total_days - 1 and (total_days > 1 or diagnostic.due_date <= start):
            title, detail, url = "Review and warm up", "Review the explanations you missed and do a short drill.", reverse("pages:assessment-section-detail", args=[diagnostic.assessment_type, scores[0]["key"]])
        elif index == total_days - 2 or total_days == 1:
            title, detail, url = "Run a timed simulation", "Complete a timed test and review your results before the assessment.", reverse("pages:assessment-full-test", args=[diagnostic.assessment_type])
        else:
            title, detail, url = f"Practice {module['title']}", "Work through questions and explanations for 15–20 minutes. Focus on accuracy first, then speed.", reverse("pages:assessment-section-detail", args=[diagnostic.assessment_type, module["key"]])
        days.append({"date": day, "key": str(day), "title": title, "detail": detail, "url": url,
                     "done": str(day) in diagnostic.completed_days})
    return days


@method_decorator(never_cache, name="dispatch")
class DiagnosticSetupView(View):
    def get(self, request):
        if request.tenant is None:
            raise Http404
        initial = {"assessment_type": request.GET.get("assessment", "prepgia"), "due_date": timezone.localdate() + timedelta(days=7)}
        form = DiagnosticSetupForm(request=request, initial=initial)
        diagnostics = _available_diagnostics(request)
        saved = diagnostics.filter(completed_at__isnull=False).first()
        active = diagnostics.filter(completed_at__isnull=True, started_at__gt=timezone.now() - timedelta(seconds=DURATION_SECONDS)).first()
        return render(request, "pages/diagnostic_setup.html", {"form": form, "saved": saved, "active": active, "page_title": "Free Assessment Diagnostic & Study Plan | MindMetric", "meta_description": "Take a free five-minute cognitive assessment diagnostic and get a personalized practice plan for your upcoming test."})

    def post(self, request):
        if request.tenant is None:
            raise Http404
        form = DiagnosticSetupForm(request.POST, request=request)
        if not form.is_valid():
            return render(request, "pages/diagnostic_setup.html", {"form": form}, status=400)
        assessment_type = form.cleaned_data["assessment_type"]
        config = get_assessment_config(assessment_type)
        existing = _available_diagnostics(request).filter(assessment_type=assessment_type, due_date=form.cleaned_data["due_date"], completed_at__isnull=True, started_at__gt=timezone.now() - timedelta(seconds=DURATION_SECONDS)).first()
        if existing:
            return redirect("pages:diagnostic-session", diagnostic_id=existing.pk)
        if not _allowed(request, assessment_type):
            raise Http404
        seed = uuid4().hex
        questions = [asdict(generate_question(str(module["key"]), "easy", f"{seed}:{module['key']}:{i}"))
                     for i in range(QUESTIONS_PER_MODULE) for module in config["modules"]]
        diagnostic = PreparationDiagnostic.objects.create(tenant=request.tenant, user=request.user if request.user.is_authenticated else None,
                                                          assessment_type=assessment_type, due_date=form.cleaned_data["due_date"], questions=questions)
        _remember(request, diagnostic)
        queue_conversion(request, "diagnostic_start", assessment_type=assessment_type, event_id=f"diagnostic-start-{diagnostic.pk}")
        return redirect("pages:diagnostic-session", diagnostic_id=diagnostic.pk)


@method_decorator(never_cache, name="dispatch")
class DiagnosticSessionView(View):
    @transaction.atomic
    def get(self, request, diagnostic_id):
        diagnostic = _owned(request, diagnostic_id)
        if not _remaining(diagnostic):
            _complete(request, diagnostic)
        if diagnostic.completed_at:
            return redirect("pages:diagnostic-plan", diagnostic_id=diagnostic.pk)
        index = len(diagnostic.answers)
        question = diagnostic.questions[index]
        return render(request, "pages/diagnostic_session.html", {"diagnostic": diagnostic, "question": _serialize_generated_question_for_player(question, False),
                      "module_title": get_module_meta(question["section_type"])["title"], "position": index + 1,
                      "total": len(diagnostic.questions), "remaining": _remaining(diagnostic), "page_title": "Your practice diagnostic | MindMetric"})

    @transaction.atomic
    def post(self, request, diagnostic_id):
        diagnostic = _owned(request, diagnostic_id)
        if diagnostic.completed_at or not _remaining(diagnostic) or request.POST.get("finish") == "1":
            _complete(request, diagnostic)
            return redirect("pages:diagnostic-plan", diagnostic_id=diagnostic.pk)
        index = len(diagnostic.answers)
        if request.POST.get("position") != str(index + 1):
            return redirect("pages:diagnostic-session", diagnostic_id=diagnostic.pk)
        answer = request.POST.get("answer")
        options = [str(value) for value in diagnostic.questions[index]["payload"]["options"]]
        if answer not in options and request.POST.get("skip") != "1":
            return HttpResponseBadRequest("Choose an answer or skip the question.")
        first_answer = answer in options and not any(item is not None for item in diagnostic.answers)
        diagnostic.answers.append(answer if answer in options else None)
        if first_answer:
            queue_conversion(request, "first_question_answered", assessment_type=diagnostic.assessment_type, mode="diagnostic")
        if len(diagnostic.answers) == len(diagnostic.questions):
            _complete(request, diagnostic)
            return redirect("pages:diagnostic-plan", diagnostic_id=diagnostic.pk)
        diagnostic.save(update_fields=["answers"])
        return redirect("pages:diagnostic-session", diagnostic_id=diagnostic.pk)


@method_decorator(never_cache, name="dispatch")
class DiagnosticPlanView(View):
    @transaction.atomic
    def get(self, request, diagnostic_id):
        diagnostic = _owned(request, diagnostic_id)
        if not diagnostic.completed_at:
            return redirect("pages:diagnostic-session", diagnostic_id=diagnostic.pk)
        scores = _scores(diagnostic)
        days = _plan(diagnostic, scores)
        review = []
        for index, question in enumerate(diagnostic.questions):
            answer = diagnostic.answers[index] if index < len(diagnostic.answers) else None
            correct = str(question["correct_answer"]["answer"])
            if answer is not None and str(answer) != correct:
                prompt = question["payload"]["prompt"]
                review.append({"module": get_module_meta(question["section_type"])["title"],
                               "question": prompt.get("question") or prompt.get("instruction"),
                               "answer": answer, "correct": correct, "explanation": prompt.get("explanation", "")})
        return render(request, "pages/diagnostic_plan.html", {"diagnostic": diagnostic, "assessment": get_assessment_config(diagnostic.assessment_type),
                      "scores": scores, "days": days, "next_day": next((day for day in days if not day["done"] and day["date"] >= timezone.localdate()), None), "review": review, "correct": sum(score["correct"] for score in scores),
                      "total": len(diagnostic.questions), "page_title": "Your personalized preparation plan | MindMetric"})

    @transaction.atomic
    def post(self, request, diagnostic_id):
        diagnostic = _owned(request, diagnostic_id)
        if not diagnostic.completed_at:
            raise Http404
        day = request.POST.get("day")
        if day not in {item["key"] for item in _plan(diagnostic, _scores(diagnostic))}:
            return HttpResponseBadRequest("Invalid study day.")
        if day in diagnostic.completed_days:
            diagnostic.completed_days.remove(day)
        else:
            diagnostic.completed_days.append(day)
        diagnostic.save(update_fields=["completed_days"])
        return redirect("pages:diagnostic-plan", diagnostic_id=diagnostic.pk)
