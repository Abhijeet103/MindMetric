"""Public employer preparation guides and editorial research import."""
from copy import deepcopy

from django.http import Http404
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils.text import slugify
from django.views.generic import TemplateView

from .hiring_research import normalize_search
from .models import EmployerAssessment, EmployerPreparationGuide
from .student import _track_titles


def is_public_platform(request):
    tenant = getattr(request, "tenant", None)
    return tenant is None or tenant.is_platform_tenant


def published_guides():
    return EmployerPreparationGuide.objects.filter(is_published=True, verified_on__isnull=False)


def guide_cards(request, query=""):
    if not is_public_platform(request):
        return []
    guides = published_guides().only("slug", "company", "industry", "scope", "summary", "verified_on")
    if query:
        query = normalize_search(query)
        guides = [guide for guide in guides if query in normalize_search(guide.company + " " + guide.industry)]
    return list(guides[:100])


def draft_from_research(job):
    if job.status != "completed" or job.tenant_id is None or not job.tenant.is_platform_tenant:
        raise ValueError("Select a completed platform research report.")
    report = deepcopy(job.report)
    sections = []
    for stage in report.get("stages", []):
        if stage.get("sources"):
            sections.append({key: stage[key] for key in ("title", "detail", "evidence", "sources")})
    for assessment in report.get("assessments", []):
        if assessment.get("sources"):
            sections.append({"title": assessment["name"], "detail": assessment["reason"], "evidence": "third_party", "sources": assessment["sources"]})
    if not sections:
        raise ValueError("This research has no sourced findings to review.")
    slug = slugify(job.company)[:140]
    if not slug:
        raise ValueError("The company name cannot be used for a public slug.")
    defaults = {"company": job.company, "scope": " · ".join(filter(None, [job.role, job.location])) or "General hiring research",
                "summary": f"Preparation for {job.company} recruitment, based on a sourced hiring research report.",
                "sections": sections, "practice": [{"key": item["key"], "reason": item["reason"]} for item in report.get("practice", [])],
                "preparation_steps": [task for step in report.get("plan", []) for task in step.get("tasks", [])][:12],
                "research": job}
    guide, created = EmployerPreparationGuide.objects.get_or_create(slug=slug, defaults=defaults)
    return guide, created


class EmployerGuideIndexView(TemplateView):
    template_name = "pages/employers/index.html"

    def get_context_data(self, **kwargs):
        if not is_public_platform(self.request):
            raise Http404
        context = super().get_context_data(**kwargs)
        query = self.request.GET.get("q", "").strip()[:120]
        context.update(guides=guide_cards(self.request, query), query=query,
                       page_title="Employer Assessment Preparation Guides | MindMetric",
                       meta_description="Explore sourced company recruitment, graduate assessment and interview preparation guides with targeted free practice exercises.")
        return context


class EmployerGuideView(TemplateView):
    template_name = "pages/employers/detail.html"

    def get_context_data(self, **kwargs):
        if not is_public_platform(self.request):
            raise Http404
        context = super().get_context_data(**kwargs)
        guide = get_object_or_404(published_guides(), slug=self.kwargs["slug"])
        titles = _track_titles(self.request)
        practice = [{**item, "title": titles[item["key"]], "url": reverse("pages:assessment-practice", args=[item["key"]])}
                    for item in guide.practice if item["key"] in titles]
        matching_entries = [entry for entry in EmployerAssessment.objects.filter(is_published=True) if normalize_search(entry.company) == normalize_search(guide.company)]
        related = list(published_guides().exclude(pk=guide.pk).filter(industry=guide.industry)[:3])
        if not related:
            related = list(published_guides().exclude(pk=guide.pk)[:3])
        context.update(guide=guide, practice=practice, sourced_entries=matching_entries, related=related,
                       page_title=f"{guide.company} Assessment & Interview Preparation | MindMetric",
                       meta_description=guide.summary[:155], diagnostic_assessment=next((item["key"] for item in practice if item["key"] in {"prepgia", "ccat", "shl_verify", "watson_glaser"}), ""))
        return context
