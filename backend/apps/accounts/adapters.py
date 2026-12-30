from __future__ import annotations

from allauth.account.adapter import DefaultAccountAdapter
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django.urls import reverse

from backend.apps.accounts.middleware import WORKSPACE_HOME, workspace_for
from backend.apps.accounts.models import AccountType
from backend.apps.tenants.auth import bind_session_to_tenant
from backend.apps.tenants.services import get_or_create_tenant_user, is_institution_tenant
from backend.apps.tenants.utils import get_default_tenant


class TenantAccountAdapter(DefaultAccountAdapter):
    # Student and recruiter accounts are separate, so one email can hold only one of them.
    error_messages = {
        **DefaultAccountAdapter.error_messages,
        "email_taken": "This email already has a MindMetric account. Sign in with it, or use a different email "
                       "(for example your work email) to create a separate recruiter account.",
    }

    def get_login_redirect_url(self, request):
        tenant = getattr(request, "tenant", None)
        bind_session_to_tenant(request, tenant)
        workspace = workspace_for(request.user, tenant)
        if tenant and request.user.is_authenticated and not (workspace == "recruiter" and is_institution_tenant(tenant)):
            get_or_create_tenant_user(tenant=tenant, user=request.user)
        if workspace:
            return reverse(WORKSPACE_HOME[workspace])
        return super().get_login_redirect_url(request)

    def get_signup_redirect_url(self, request):
        bind_session_to_tenant(request)
        workspace = workspace_for(request.user, getattr(request, "tenant", None))
        if workspace:
            return reverse(WORKSPACE_HOME[workspace])
        return super().get_signup_redirect_url(request)


class TenantSocialAccountAdapter(DefaultSocialAccountAdapter):
    def save_user(self, request, sociallogin, form=None):
        user = super().save_user(request, sociallogin, form=form)
        tenant = getattr(request, "tenant", None)
        if user.tenant_id is None:
            # Institutional access is represented by TenantMembership, not by
            # changing the user's home/platform tenant.
            user.tenant = get_default_tenant() if is_institution_tenant(tenant) else tenant or get_default_tenant()
            user.save(update_fields=["tenant"])
        # A brand-new account created from the recruiter sign-in becomes a recruiter,
        # the same as choosing "Recruiter" on the email signup form.
        next_url = (getattr(sociallogin, "state", None) or {}).get("next") or ""
        if next_url.startswith("/recruiter/") and not user.is_recruiter:
            user.account_type = AccountType.RECRUITER
            user.save(update_fields=["account_type"])
            from backend.apps.billing.recruiter_credits import grant_welcome_credits

            grant_welcome_credits(user)
        return user
