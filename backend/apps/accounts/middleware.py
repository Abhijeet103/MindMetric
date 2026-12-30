from django.contrib.auth import logout
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import redirect
from django.urls import reverse

from backend.apps.tenants.services import is_institution_tenant


def workspace_for(user, tenant):
    if not user.is_authenticated:
        return None
    if is_institution_tenant(tenant) and user.is_tenant_admin and user.tenant_id == tenant.pk:
        return "university"
    if user.is_recruiter:
        return "recruiter"
    return None


WORKSPACE_HOME = {"university": "pages:institution-workspace", "recruiter": "pages:recruiter-dashboard"}


class WorkspaceBoundaryMiddleware:
    """Keep staff sessions out of learner views, including explicit login next URLs."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.workspace = workspace_for(request.user, request.tenant)
        # Stop before tenant profiles or automatic learner memberships are created.
        if request.workspace == "recruiter" and is_institution_tenant(request.tenant):
            logout(request)
            return HttpResponseForbidden("Use your recruiter account on the main MindMetric recruiting site.")
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        workspace = request.workspace
        if not workspace:
            return None
        path = request.path_info
        match = request.resolver_match
        if path.startswith("/api/tests/") or (
            path.startswith("/api/billing/")
            and match.url_name != "billing-recruiter-paypal-return"
            and not match.url_name.endswith("-webhook")
        ):
            return JsonResponse({"error": "A learner account is required."}, status=403)
        if match.namespace not in ("pages", "tenants") and not path.startswith("/blog/"):
            return None
        # Public assessment links and research consent/withdrawal remain accessible.
        if path.startswith(("/assess/", "/research/")) or match.url_name in {
            "feedback", "legal-page", "practice-catalog", "public-reads",
        }:
            return None
        home = reverse(WORKSPACE_HOME[workspace])
        if path.startswith(home):
            return None
        if request.method in ("GET", "HEAD"):
            return redirect(home)
        return HttpResponseForbidden("This action is unavailable in your workspace.")
