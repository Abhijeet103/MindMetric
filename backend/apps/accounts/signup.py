"""Verify a mailbox before creating a password account or any related records."""
import hashlib
import logging
import secrets
from urllib.parse import urlencode

from allauth.account.adapter import get_adapter
from allauth.account.views import SignupView
from django import forms
from django.core.cache import cache
from django.core.mail import send_mail
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .models import AccountType, User

logger = logging.getLogger(__name__)
LINK_SECONDS = 30 * 60
SESSION_KEY = "verified_signup_token"


def cache_key(value):
    return "signup:" + hashlib.sha256(value.encode()).hexdigest()


def pending(request, token):
    if not token:
        return None
    record = cache.get(cache_key(token))
    if record and record["host"] == request.get_host() and record["tenant"] == request.tenant.pk:
        return record
    return None


class EmailStartForm(forms.Form):
    email = forms.EmailField(max_length=254, widget=forms.EmailInput(attrs={"autocomplete": "email"}))
    account_type = forms.ChoiceField(choices=AccountType.choices, required=False)

    def clean_email(self):
        email = get_adapter().clean_email(self.cleaned_data["email"].lower())
        if User.objects.filter(email__iexact=email).exists():
            raise get_adapter().validation_error("email_taken")
        return email


@never_cache
@require_GET
def verify_signup(request, token):
    # Link previews must not consume the verification. Only signup can do that.
    record = pending(request, token)
    if not record:
        return render(request, "account/signup_notice.html", {"expired": True}, status=400)
    request.session.cycle_key()
    request.session[SESSION_KEY] = token
    response = redirect(reverse("account_signup") + "?" + urlencode({"as": record["role"], "finish": record["flow"]}))
    response["Referrer-Policy"] = "no-referrer"
    return response


class VerifiedSignupView(SignupView):
    # Retain allauth's signup rate limit, CSRF protection and password validation.
    def get_form(self, form_class=None):
        self.finishing = "finish" in self.request.GET
        self.token = self.request.session.get(SESSION_KEY) if self.finishing else None
        self.record = pending(self.request, self.token)
        # An older tab must never set the password for a second mailbox.
        if not self.record or self.record["flow"] != self.request.GET.get("finish"):
            self.record = None
            return super().get_form(EmailStartForm)
        form = super().get_form(form_class)
        for name, value in (("email", self.record["email"]), ("account_type", self.record["role"])):
            form.fields[name].disabled = True
            form.initial[name] = value
        return form

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["verified_signup"] = self.record
        if self.record:
            context["account_base"] = "business_base.html" if self.record["role"] == "recruiter" else "base.html"
        return context

    def get_template_names(self):
        if self.finishing and not self.record:
            return ["account/signup_notice.html"]
        return super().get_template_names()

    def form_valid(self, form):
        request = self.request
        if self.finishing:
            if not self.record or not cache.delete(cache_key(self.token)):
                return render(request, "account/signup_notice.html", {"expired": True}, status=400)
            request.session.pop(SESSION_KEY, None)
            get_adapter().stash_verified_email(request, self.record["email"])
            return super().form_valid(form)

        email = form.cleaned_data["email"]
        role = form.cleaned_data["account_type"] or AccountType.STUDENT
        token = secrets.token_urlsafe(32)
        cooldown = cache_key("resend:" + email)
        if cache.add(cooldown, True, 60):
            record = {"flow": secrets.token_urlsafe(12), "email": email, "role": role, "host": request.get_host(),
                      "tenant": request.tenant.pk, "next": self.get_next_url()}
            cache.set(cache_key(token), record, LINK_SECONDS)
            link = request.build_absolute_uri(reverse("verify-signup", args=[token]))
            try:
                delivered = send_mail(
                    "Verify your email for MindMetric",
                    f"Finish creating your MindMetric {role} account by opening this link:\n\n{link}\n\n"
                    "This link expires in 30 minutes. If you did not request it, ignore this email.",
                    None, [email],
                )
            except Exception:
                logger.exception("Signup verification delivery failed")
                delivered = False
            if not delivered:
                cache.delete_many([cooldown, cache_key(token)])
                form.add_error(None, "We couldn't send your verification link. Please try again.")
                return self.form_invalid(form)
        return render(request, "account/signup_notice.html", {"sent": True, "email": email, "role": role,
                                                               "next": self.get_next_url()})

    def get_success_url(self):
        return self.record["next"] or ("/recruiter/" if self.record["role"] == "recruiter" else "/")
