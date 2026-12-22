from __future__ import annotations

from types import SimpleNamespace
from urllib.parse import urlparse

from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from backend.apps.assessments.config import ASSESSMENT_CONFIG
from backend.apps.pages.models import LegalPage, EmployerPreparationGuide
from backend.apps.pages.guides import iter_assessment_guides, iter_module_guides
from backend.apps.pages.seo import canonical_site_url, public_assessment_types


def _published_legal_slugs() -> list[str]:
    try:
        return list(LegalPage.objects.filter(is_published=True).values_list("slug", flat=True))
    except Exception:  # No database available (e.g. database-free tests).
        return []


class PublicPageSitemap(Sitemap):
    def __init__(self, tenant=None):
        self.tenant = tenant

    def get_urls(self, page=1, site=None, protocol=None):
        parsed_site_url = urlparse(canonical_site_url())
        canonical_site = SimpleNamespace(domain=parsed_site_url.netloc)
        return super().get_urls(
            page=page,
            site=canonical_site,
            protocol=parsed_site_url.scheme,
        )

    def items(self):
        pages = [
            ("pages:home", ()),
            ("blog-index", ()),
            ("blog-perceptual-speed-practice", ()),
            ("blog-timed-numerical-reasoning", ()),
            ("pages:pricing", ()),
            ("pages:practice", ()),
            ("pages:diagnostic-setup", ()),
            ("pages:company-lookup", ()),
            ("pages:employer-guides", ()),
            ("pages:business-home", ()),
            *(("pages:business-solution", (key,)) for key in ("recruiting", "universities", "training-providers")),
        ]
        enabled = public_assessment_types(self.tenant)
        for assessment_slug, assessment in ASSESSMENT_CONFIG.items():
            if assessment_slug not in enabled:
                continue
            pages.append(("pages:assessment-practice", (assessment_slug,)))
            pages.extend(
                (
                    "pages:assessment-section-detail",
                    (assessment_slug, str(module["key"])),
                )
                for module in assessment["modules"]
            )
        pages.extend(
            ("pages:assessment-guide", (guide["slug"],))
            for guide in iter_assessment_guides()
        )
        pages.extend(
            ("pages:module-guide", (assessment_slug, module_slug))
            for assessment_slug, module_slug in iter_module_guides()
        )
        try:
            guide_slugs = list(EmployerPreparationGuide.objects.filter(is_published=True, verified_on__isnull=False).values_list("slug", flat=True))
        except Exception:  # Database-free sitemap tests.
            guide_slugs = []
        pages.extend(("pages:employer-guide", (slug,)) for slug in guide_slugs)
        pages.extend(("pages:legal-page", (slug,)) for slug in _published_legal_slugs())
        return pages

    def location(self, item):
        route_name, args = item
        return reverse(route_name, args=args)

    def changefreq(self, item):
        route_name, _ = item
        if route_name == "pages:home":
            return "daily"
        if route_name == "pages:legal-page":
            return "yearly"
        return "weekly"

    def priority(self, item):
        route_name, _ = item
        priorities = {
            "pages:home": 1.0,
            "pages:practice": 0.9,
            "pages:assessment-practice": 0.8,
            "pages:assessment-section-detail": 0.7,
            "pages:assessment-guide": 0.85,
            "pages:module-guide": 0.75,
            "pages:pricing": 0.5,
            "pages:company-lookup": 0.6,
            "pages:legal-page": 0.2,
        }
        return priorities.get(route_name, 0.5)
