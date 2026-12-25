"""Organization marketing, workspace requests and institution manager tools."""
from django import forms
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.db.models import Count, Q
from django.http import Http404
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
import logging
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache
from django.views.generic import TemplateView

from backend.apps.assessments.models import Attempt, AttemptStatus
from backend.apps.tenants.forms import EnrollmentCodeGenerateForm, StudentInviteBulkForm
from backend.apps.tenants.models import EnrollmentMode, MembershipStatus, TenantEnrollmentCode, TenantStudentInvite, TenantUser, TenantMembership
from backend.apps.tenants.services import is_institution_tenant

from .analytics import queue_conversion
from .employer_guides import is_public_platform
from .models import SaleInquiry
from .emails import send_sale_inquiry_notification

logger = logging.getLogger(__name__)

SOLUTIONS = {
    "recruiting": {
        "label": "Recruiting teams", "title": "Hire for the mind.", "headline": "Hire for the mind.",
        "lede": "In the age of AI, knowledge is accessible. Thinking is the differentiator. See how candidates reason, recognise patterns and solve unfamiliar problems.",
        "features": [("Assess cognitive potential", "Explore fluid reasoning, learning, working memory, rule switching, spatial and critical reasoning, unfamiliar problem-solving and visual attention."), ("Give candidates a common starting point", "Use the same question form and scoring rules within a hiring cohort, with clear instructions and examples before the timer starts."), ("See how people solve problems", "Review performance by cognitive domain and consider it alongside interviews and role-relevant evidence.")],
        "cta": "Create recruiter account", "description": "Hire for the mind with MindMetric cognitive potential assessments. Explore logical, abstract, spatial and numerical reasoning through self-contained candidate challenges.",
    },
    "universities": {
        "label": "Universities & placement cells", "title": "Campus placement and career readiness assessment platform", "headline": "Get every cohort ready for employer tests.",
        "lede": "Give students a dedicated practice portal for aptitude tests, graduate recruitment and internships, and see where each cohort needs support.",
        "features": [("A dedicated university practice portal", "Provide students with an institution-specific website and choose which practice tracks your programme offers."), ("Invite a student cohort", "Pre-add student email addresses or distribute enrollment codes with a usage limit. Learners can create their own accounts."), ("Placement preparation and progress", "Use timed aptitude practice and employer guides to organize placement preparation. Review enrollment and completed practice activity in your own workspace.")],
        "cta": "Request university workspace", "description": "A university placement preparation portal with aptitude practice, student enrollment, institutional access and cohort progress for career centres and placement cells.",
    },
    "training-providers": {
        "label": "Training providers", "title": "Assessment practice portal for training providers", "headline": "Your own practice portal for every intake.",
        "lede": "Offer trainees, apprentices and coaching cohorts an online practice environment on a dedicated organization website.",
        "features": [("Your training environment", "Use your own organization name and a dedicated portal with the assessment tracks you need."), ("Learner access management", "Invite individual learners or share limited enrollment codes according to your configured access plan."), ("Track training activity", "Review participant enrollment, practice progress and timed assessment completions to identify where training needs more attention.")],
        "cta": "Request training workspace", "description": "Create a dedicated assessment preparation website for coaching institutes, apprenticeships, skills academies and employee training programmes.",
    },
}


class BusinessHomeView(TemplateView):
    template_name = "pages/business/home.html"

    def get_context_data(self, **kwargs):
        if not is_public_platform(self.request):
            raise Http404
        context = super().get_context_data(**kwargs)
        context.update(solutions=SOLUTIONS.items(), page_title="Assessment Platform for Organizations | MindMetric",
                       meta_description="Recruit candidates, prepare university students and train learners with online assessments, question imports, dedicated practice portals and cohort progress.")
        return context


class BusinessSolutionView(TemplateView):
    template_name = "pages/business/solution.html"

    def get_context_data(self, **kwargs):
        if not is_public_platform(self.request):
            raise Http404
        key = self.kwargs["solution"]
        if key not in SOLUTIONS:
            raise Http404
        context = super().get_context_data(**kwargs)
        solution = SOLUTIONS[key]
        context.update(solution=solution, solution_key=key, page_title="Cognitive Ability Tests for Hiring | MindMetric" if key == "recruiting" else f'{solution["title"]} | MindMetric', meta_description=solution["description"], solutions=SOLUTIONS.items())
        return context


class WorkspaceRequestForm(forms.ModelForm):
    solution = forms.ChoiceField(choices=[(key, value["label"]) for key, value in SOLUTIONS.items()], label="What will you use MindMetric for?")
    preferred_subdomain = forms.SlugField(max_length=50, required=False, label="Preferred portal name (optional)", help_text="For example, your university abbreviation. We will confirm availability during setup.")
    website = forms.CharField(required=False, widget=forms.HiddenInput)
    field_order = ("solution", "full_name", "email", "organization", "team_size", "preferred_subdomain", "message", "marketing_opt_in")

    class Meta:
        model = SaleInquiry
        fields = ("full_name", "email", "organization", "team_size", "message", "marketing_opt_in")
        labels = {"team_size": "Estimated number of learners or candidates", "message": "Tell us about your programme or hiring needs",
                  "marketing_opt_in": "Email me occasional MindMetric product news"}
        widgets = {"message": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in ("full_name", "organization", "team_size"):
            self.fields[field].required = True
        self.fields["email"].label = "Work email"


class WorkspaceRequestView(View):
    template_name = "pages/business/request.html"

    def get(self, request):
        if not is_public_platform(request):
            raise Http404
        return self.render_form(request, WorkspaceRequestForm(initial={"solution": request.GET.get("for", "universities")}))

    def render_form(self, request, form, status=200):
        return render(request, self.template_name, {"form": form, "page_title": "Request an organization workspace | MindMetric"}, status=status)

    def post(self, request):
        if not is_public_platform(request):
            raise Http404
        form = WorkspaceRequestForm(request.POST)
        if form.is_valid() and not form.cleaned_data["website"]:
            inquiry = form.save(commit=False)
            inquiry.tenant = request.tenant
            inquiry.source_page = f'business_{form.cleaned_data["solution"]}'
            prefix = form.cleaned_data["preferred_subdomain"]
            if prefix:
                inquiry.message = f"Requested portal name: {prefix.lower()}\n\n{inquiry.message}"
            inquiry.save()
            try:
                send_sale_inquiry_notification(inquiry)
            except Exception:
                logger.exception("Workspace request saved but notification failed (inquiry %s)", inquiry.pk)
            queue_conversion(request, "generate_lead", event_id=f"workspace-request-{inquiry.pk}")
            # The existing sales-inquiry queue is the system of record for provisioning.
            return redirect("pages:business-request-confirmed")
        form.add_error(None, "Please check the request details and try again.")
        return self.render_form(request, form, status=400)


class WorkspaceRequestConfirmedView(TemplateView):
    template_name = "pages/business/request_confirmed.html"


@method_decorator(never_cache, name="dispatch")
class InstitutionWorkspaceView(LoginRequiredMixin, View):
    login_url = "/login/"

    def dispatch(self, request, *args, **kwargs):
        tenant = getattr(request, "tenant", None)
        if not is_institution_tenant(tenant) or not tenant.is_active:
            raise Http404
        if request.user.is_authenticated and not (request.user.is_superuser or (request.user.is_tenant_admin and request.user.tenant_id == tenant.pk)):
            raise PermissionDenied("Only this institution's administrators can manage learners.")
        return super().dispatch(request, *args, **kwargs)

    def context(self, request, *, invite_form=None, code_form=None):
        tenant = request.tenant
        joined = TenantUser.objects.filter(tenant=tenant, identity__is_tenant_admin=False, identity__is_superuser=False)
        attempts = Attempt.objects.filter(tenant=tenant, user__is_tenant_admin=False, user__is_superuser=False)
        learners = joined.annotate(completed=Count("identity__attempts", filter=Q(identity__attempts__tenant=tenant, identity__attempts__status=AttemptStatus.COMPLETED)))
        return {"page_title": f"{tenant.name} workspace | MindMetric", "organization_workspace": True, "tenant": tenant,
                "invite_form": invite_form if invite_form is not None else StudentInviteBulkForm(),
                "code_form": code_form if code_form is not None else EnrollmentCodeGenerateForm(),
                "can_enroll": bool(tenant.default_plan_code), "code_required": tenant.enrollment_mode == EnrollmentMode.CODE_REQUIRED,
                "join_url": request.build_absolute_uri(reverse("pages:login")),
                "invites": TenantStudentInvite.objects.filter(tenant=tenant).order_by("-created_at")[:100],
                "codes": TenantEnrollmentCode.objects.filter(tenant=tenant).order_by("-created_at")[:25],
                "learners": learners.order_by("-joined_at")[:100], "joined_count": joined.count(),
                "active_count": TenantMembership.objects.filter(tenant=tenant, user__is_tenant_admin=False, user__is_superuser=False, status=MembershipStatus.ACTIVE, access_expires_at__gt=timezone.now()).count(),
                "attempt_count": attempts.filter(status=AttemptStatus.COMPLETED).count()}

    def get(self, request):
        return render(request, "pages/business/workspace.html", self.context(request))

    def post(self, request):
        tenant = request.tenant
        action = request.POST.get("action")
        if action in {"invite", "code"} and not tenant.default_plan_code:
            messages.error(request, "Ask MindMetric to configure your institution access plan before inviting learners.")
            return redirect("pages:institution-workspace")
        if action == "invite":
            form = StudentInviteBulkForm(request.POST)
            if form.is_valid():
                rows = form.cleaned_data["students"]
                if len(rows) > 100:
                    form.add_error("students", "Invite up to 100 learners at a time.")
                else:
                    with transaction.atomic():
                        for email, name in rows:
                            TenantStudentInvite.objects.update_or_create(tenant=tenant, email=email, defaults={"full_name": name[:255], "is_active": True})
                    messages.success(request, f"Added {len(rows)} learner invitation(s). Share your portal sign-in link with them.")
                    return redirect("pages:institution-workspace")
            return render(request, "pages/business/workspace.html", self.context(request, invite_form=form), status=400)
        if action == "code" and tenant.enrollment_mode == EnrollmentMode.CODE_REQUIRED:
            form = EnrollmentCodeGenerateForm(request.POST)
            if form.is_valid():
                if form.cleaned_data["max_uses"] > 500:
                    form.add_error("max_uses", "Use at most 500 invitations per code.")
                elif form.cleaned_data["expires_at"] and form.cleaned_data["expires_at"] <= timezone.now():
                    form.add_error("expires_at", "Choose a future expiration date.")
                else:
                    raw = TenantEnrollmentCode.generate_raw_code()
                    TenantEnrollmentCode.objects.create(tenant=tenant, label=form.cleaned_data["label"], code=raw, code_prefix=raw[:7], code_hash=TenantEnrollmentCode.hash_code(raw), expires_at=form.cleaned_data["expires_at"], max_uses=form.cleaned_data["max_uses"], created_by=request.user)
                    messages.success(request, "Enrollment code created. Share it with learners along with the sign-in link.")
                    return redirect("pages:institution-workspace")
            return render(request, "pages/business/workspace.html", self.context(request, code_form=form), status=400)
        if action == "revoke_invite":
            invite_id = request.POST.get("invite_id", "")
            if invite_id.isdigit():
                TenantStudentInvite.objects.filter(tenant=tenant, pk=invite_id, accepted_at__isnull=True).update(is_active=False)
            return redirect("pages:institution-workspace")
        if action == "disable_code":
            code_id = request.POST.get("code_id", "")
            if code_id.isdigit():
                TenantEnrollmentCode.objects.filter(tenant=tenant, pk=code_id).update(is_active=False)
            return redirect("pages:institution-workspace")
        raise Http404
