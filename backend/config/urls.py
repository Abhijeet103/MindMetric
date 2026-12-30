from __future__ import annotations

from django.contrib import admin
from django.conf import settings
from django.contrib.sitemaps.views import sitemap
from django.urls import include, path
from django.views.generic import TemplateView

from backend.apps.accounts.signup import VerifiedSignupView, verify_signup
from backend.apps.pages.seo import canonical_site_url
from backend.apps.pages.sitemaps import PublicPageSitemap
from backend.apps.billing.views import PayPalWebhookView

admin.site.site_header = "MindMetric Admin"
admin.site.site_title = "MindMetric"
admin.site.index_title = "MindMetric Administration"


def public_sitemap(request):
    from backend.apps.tenants.utils import get_default_tenant
    tenant = getattr(request, "tenant", None)
    if tenant is not None and tenant.slug != settings.DEFAULT_TENANT_SLUG:
        tenant = get_default_tenant()
    return sitemap(request, sitemaps={"public": PublicPageSitemap(tenant)})


urlpatterns = [
    path("blog/", TemplateView.as_view(template_name="journal/index.html"), name="blog-index"),
    path("blog/perceptual-speed-practice/", TemplateView.as_view(template_name="journal/perceptual-speed-practice.html"), name="blog-perceptual-speed-practice"),
    path("blog/timed-numerical-reasoning/", TemplateView.as_view(template_name="journal/timed-numerical-reasoning.html"), name="blog-timed-numerical-reasoning"),
    path(
        "robots.txt",
        TemplateView.as_view(
            template_name="robots.txt",
            content_type="text/plain",
            extra_context={"site_url": canonical_site_url()},
        ),
        name="robots",
    ),
    path(
        "sitemap.xml",
        public_sitemap,
        name="sitemap",
    ),
    path("", include("backend.apps.pages.urls")),
    path("admin/", admin.site.urls),
    path("accounts/signup/", VerifiedSignupView.as_view()),
    path("accounts/verify-signup/<slug:token>/", verify_signup, name="verify-signup"),
    path("accounts/", include("allauth.urls")),
    path("api/auth/", include("backend.apps.accounts.urls")),
    path("api/billing/", include("backend.apps.billing.urls")),
    # Accept existing provider deliveries directly: POST webhooks must not redirect.
    path("billing/paypal/webhook/", PayPalWebhookView.as_view(), name="billing-paypal-webhook-legacy"),
    path("api/tests/", include("backend.apps.assessments.urls")),
    path("tenant-access/", include("backend.apps.tenants.urls")),
]
