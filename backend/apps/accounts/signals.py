from __future__ import annotations

from allauth.account.signals import user_signed_up
from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver
from django.utils import timezone

from backend.apps.tenants.auth import bind_session_to_tenant

from .emails import queue_welcome_email


def _queue_welcome_email_once(user) -> None:
    if user.welcome_email_sent_at or not user.email:
        return
    user.welcome_email_sent_at = timezone.now()
    user.save(update_fields=["welcome_email_sent_at"])
    queue_welcome_email(user.id)


@receiver(user_signed_up)
def handle_user_signed_up(request, user, **kwargs):
    from backend.apps.pages.analytics import queue_conversion

    queue_conversion(request, "sign_up", method="google" if kwargs.get("sociallogin") else "email")
    _queue_welcome_email_once(user)


@receiver(user_logged_in)
def handle_user_logged_in(sender, request, user, **kwargs):
    bind_session_to_tenant(request)
    if not user.is_recruiter and not user.is_tenant_admin:
        from backend.apps.pages.diagnostic import claim_guest_diagnostics

        claim_guest_diagnostics(request, user)
    _queue_welcome_email_once(user)
