from __future__ import annotations

import json
import re
from urllib.parse import urlparse, urlunparse

from django.conf import settings
from django.urls import reverse

from backend.apps.assessments.config import ASSESSMENT_CCAT, ASSESSMENT_PREPGIA, PRACTICE_TRACK_LIBRARY
from backend.apps.pages.guides import (
    resolve_assessment_guide,
    resolve_module_guide,
)

INDEXABLE_VIEWS = {
    "pages:home",
    "blog-index",
    "blog-perceptual-speed-practice",
    "blog-timed-numerical-reasoning",
    "pages:diagnostic-setup",
    "pages:pricing",
    "pages:practice",
    "pages:assessment-practice",
    "pages:assessment-section-detail",
    "pages:assessment-guide",
    "pages:module-guide",
    "pages:company-lookup",
    "pages:employer-guides",
    "pages:employer-guide",
    "pages:business-home",
    "pages:business-solution",
    "pages:legal-page",
}

GA4_MEASUREMENT_ID_PATTERN = re.compile(r"^G-[A-Z0-9]+$")

ASSESSMENT_SEO_METADATA = {
    ASSESSMENT_PREPGIA: {
        "page_title": "Free Thomas GIA Practice Test: Questions & Timed Prep | MindMetric",
        "meta_description": (
            "Prepare for the Thomas International General Intelligence Assessment (GIA) "
            "with free practice questions, timed section drills and a full-test simulation."
        ),
        "schema_name": "Thomas GIA Practice Test",
    },
    ASSESSMENT_CCAT: {
        "page_title": "Free CCAT Practice Test & Aptitude Prep | MindMetric",
        "meta_description": (
            "Prepare for the Criteria Cognitive Aptitude Test (CCAT) with free practice "
            "questions, answer explanations, timed drills and a 15-minute test simulation."
        ),
        "schema_name": "CCAT Practice Test",
    },
}

MODULE_SEO_METADATA = {
    ASSESSMENT_PREPGIA: {
        "reasoning": {
            "page_title": "Thomas GIA Reasoning Practice Test & Questions | MindMetric",
            "meta_description": (
                "Practice Thomas GIA Reasoning questions using comparisons, "
                "transitive logic and timed exercises for the Thomas International GIA."
            ),
        },
        "perceptual_speed": {
            "page_title": "Thomas GIA Perceptual Speed Aptitude Test Practice | MindMetric",
            "meta_description": (
                "Practice Thomas GIA Perceptual Speed questions with timed letter-pair "
                "matching exercises for the General Intelligence Assessment."
            ),
        },
        "number_speed_accuracy": {
            "page_title": "Thomas GIA Number Speed & Accuracy Practice | MindMetric",
            "meta_description": (
                "Practice Thomas GIA Number Speed and Accuracy questions with timed "
                "numerical comparison exercises and immediate feedback."
            ),
        },
        "word_meaning": {
            "page_title": "Thomas GIA Word Meaning Practice Test | MindMetric",
            "meta_description": (
                "Practice Thomas GIA Word Meaning questions with vocabulary, "
                "word-group and odd-one-out exercises for the Thomas International GIA."
            ),
        },
        "spatial_visualization": {
            "page_title": "Thomas GIA Spatial Visualisation Practice Test | MindMetric",
            "meta_description": (
                "Practice Thomas GIA Spatial Visualisation questions covering rotated "
                "shapes, mirrored figures and fast visual comparisons."
            ),
        },
    },
    ASSESSMENT_CCAT: {
        "ccat_numerical": {
            "page_title": "CCAT Numerical Reasoning Practice Test | MindMetric",
            "meta_description": (
                "Practice Criteria CCAT numerical reasoning questions covering number "
                "series, ratios, percentages and quantitative problem solving."
            ),
        },
        "ccat_verbal": {
            "page_title": "CCAT Verbal Reasoning Practice Test | MindMetric",
            "meta_description": (
                "Practice Criteria CCAT verbal reasoning questions with analogies, "
                "vocabulary, sentence logic and word-group exercises."
            ),
        },
        "ccat_spatial": {
            "page_title": "CCAT Spatial and Abstract Reasoning Practice | MindMetric",
            "meta_description": (
                "Practice Criteria CCAT spatial and abstract reasoning questions "
                "covering visual patterns, transformations and non-verbal logic."
            ),
        },
    },
}


def assessment_seo_metadata(assessment_type: str, fallback_title: str) -> dict[str, str]:
    return ASSESSMENT_SEO_METADATA.get(
        assessment_type,
        {
            "page_title": f"{fallback_title} Practice Test | MindMetric",
            "meta_description": (
                f"Prepare for {fallback_title} with module practice, timed questions "
                "and full mock tests on MindMetric."
            ),
            "schema_name": f"{fallback_title} Practice Test",
        },
    )


def module_seo_metadata(
    assessment_type: str,
    module_key: str,
    assessment_title: str,
    module_title: str,
    fallback_description: str,
) -> dict[str, str]:
    return MODULE_SEO_METADATA.get(assessment_type, {}).get(
        module_key,
        {
            "page_title": (
                f"{assessment_title} {module_title} Practice Test | MindMetric"
            ),
            "meta_description": fallback_description,
        },
    )


def public_assessment_types(tenant=None):
    """Only publicly enabled catalog entries should appear in the XML sitemap."""
    from backend.apps.assessments.models import AssessmentTrack, PracticeTrackVisibility
    from backend.apps.tenants.services import tenant_allows_assessment

    overrides = {}
    if tenant is not None:
        for track in AssessmentTrack.objects.filter(tenant=tenant, is_active=True):
            overrides[track.assessment_type] = track.visibility_state
        for track in AssessmentTrack.objects.filter(tenant__isnull=True, is_active=True):
            overrides.setdefault(track.assessment_type, track.visibility_state)
    return {key for key, track in PRACTICE_TRACK_LIBRARY.items()
            if track.get("route_enabled") and tenant_allows_assessment(tenant, key)
            and overrides.get(key, track.get("default_visibility_state")) == PracticeTrackVisibility.ACCESSIBLE}


def canonical_site_url() -> str:
    configured_url = settings.SITE_URL.rstrip("/")
    parsed = urlparse(configured_url)
    hostname = parsed.hostname or ""
    if hostname.startswith("www."):
        hostname = hostname[4:]
        port = f":{parsed.port}" if parsed.port else ""
        parsed = parsed._replace(netloc=f"{hostname}{port}")
    return urlunparse(parsed).rstrip("/")


def _canonical_path(request) -> str:
    match = request.resolver_match
    if match and match.view_name == "pages:section-detail":
        return reverse(
            "pages:assessment-section-detail",
            args=["prepgia", match.kwargs["slug"]],
        )
    if match and match.view_name == "pages:full-test":
        return reverse("pages:assessment-full-test", args=["prepgia"])
    return request.path


def seo_context(request):
    site_url = canonical_site_url()
    canonical_url = f"{site_url}{_canonical_path(request)}"
    view_name = request.resolver_match.view_name if request.resolver_match else ""
    robots_content = "index,follow" if view_name in INDEXABLE_VIEWS else "noindex,nofollow"
    if view_name in {"pages:company-lookup", "pages:employer-guides"} and (request.GET.get("q") or request.GET.get("company")):
        robots_content = "noindex,follow"
    # Tenant-specific duplicates must not compete with the public apex site.
    tenant = getattr(request, "tenant", None)
    if tenant is not None and getattr(tenant, "slug", settings.DEFAULT_TENANT_SLUG) != settings.DEFAULT_TENANT_SLUG:
        robots_content = "noindex,nofollow"
    elif tenant is not None and getattr(tenant, "pk", None) and view_name in {"pages:assessment-practice", "pages:assessment-section-detail"}:
        assessment_type = request.resolver_match.kwargs.get("assessment_slug")
        if assessment_type not in public_assessment_types(tenant):
            robots_content = "noindex,follow"
    analytics_enabled = not request.path.startswith("/research/") and settings.IS_PRODUCTION and GA4_MEASUREMENT_ID_PATTERN.fullmatch(settings.GOOGLE_ANALYTICS_MEASUREMENT_ID)
    conversion_events = []
    if analytics_enabled and not request.headers.get("HX-Request"):
        from .analytics import payment_events, take_conversions
        conversion_events = take_conversions(request) + payment_events(request)

    graph = [
        {
            "@type": "Organization",
            "@id": f"{site_url}/#organization",
            "name": "MindMetric",
            "url": f"{site_url}/",
            "logo": {
                "@type": "ImageObject",
                "url": f"{site_url}/static/favicons/android-chrome-512x512.png",
                "width": 512,
                "height": 512,
            },
            "email": settings.CONTACT_EMAIL,
        },
        {
            "@type": "WebSite",
            "@id": f"{site_url}/#website",
            "name": "MindMetric",
            "url": f"{site_url}/",
            "publisher": {"@id": f"{site_url}/#organization"},
        },
    ]
    if view_name == "pages:home":
        graph.append(
            {
                "@type": "WebApplication",
                "name": "MindMetric",
                "url": f"{site_url}/",
                "applicationCategory": "EducationalApplication",
                "operatingSystem": "Web",
                "description": "Timed practice for the online assessments employers use to screen internship and new-grad applicants.",
                "offers": {
                    "@type": "Offer",
                    "price": "0",
                    "priceCurrency": "USD",
                },
                "publisher": {"@id": f"{site_url}/#organization"},
            }
        )
    elif view_name == "pages:assessment-practice":
        assessment_slug = request.resolver_match.kwargs.get("assessment_slug", "")
        metadata = assessment_seo_metadata(assessment_slug, assessment_slug.upper())
        graph.append(
            {
                "@type": "BreadcrumbList",
                "@id": f"{canonical_url}#breadcrumb",
                "itemListElement": [
                    {
                        "@type": "ListItem",
                        "position": 1,
                        "name": "Practice Tests",
                        "item": f"{site_url}{reverse('pages:practice')}",
                    },
                    {
                        "@type": "ListItem",
                        "position": 2,
                        "name": metadata["schema_name"],
                        "item": canonical_url,
                    },
                ],
            }
        )
    elif view_name == "pages:assessment-section-detail":
        assessment_slug = request.resolver_match.kwargs.get("assessment_slug", "")
        module_slug = request.resolver_match.kwargs.get("slug", "")
        assessment_metadata = assessment_seo_metadata(
            assessment_slug,
            assessment_slug.upper(),
        )
        module_metadata = MODULE_SEO_METADATA.get(assessment_slug, {}).get(
            module_slug,
            {},
        )
        graph.append(
            {
                "@type": "BreadcrumbList",
                "@id": f"{canonical_url}#breadcrumb",
                "itemListElement": [
                    {
                        "@type": "ListItem",
                        "position": 1,
                        "name": "Practice Tests",
                        "item": f"{site_url}{reverse('pages:practice')}",
                    },
                    {
                        "@type": "ListItem",
                        "position": 2,
                        "name": assessment_metadata["schema_name"],
                        "item": (
                            f"{site_url}"
                            f"{reverse('pages:assessment-practice', args=[assessment_slug])}"
                        ),
                    },
                    {
                        "@type": "ListItem",
                        "position": 3,
                        "name": module_metadata.get(
                            "page_title",
                            module_slug.replace("_", " ").title(),
                        ).split(" | ", 1)[0],
                        "item": canonical_url,
                    },
                ],
            }
        )
    elif view_name == "pages:assessment-guide":
        assessment_slug = request.resolver_match.kwargs.get(
            "assessment_guide_slug",
            "",
        )
        guide = resolve_assessment_guide(assessment_slug)
        if guide:
            practice_url = (
                f"{site_url}"
                f"{reverse('pages:assessment-practice', args=[guide['assessment_type']])}"
            )
            graph.extend(
                [
                    {
                        "@type": "BreadcrumbList",
                        "@id": f"{canonical_url}#breadcrumb",
                        "itemListElement": [
                            {
                                "@type": "ListItem",
                                "position": 1,
                                "name": "Practice Tests",
                                "item": f"{site_url}{reverse('pages:practice')}",
                            },
                            {
                                "@type": "ListItem",
                                "position": 2,
                                "name": guide["title"],
                                "item": canonical_url,
                            },
                        ],
                    },
                    {
                        "@type": "Article",
                        "@id": f"{canonical_url}#article",
                        "headline": guide["page_title"].split(" | ", 1)[0],
                        "description": guide["meta_description"],
                        "mainEntityOfPage": canonical_url,
                        "about": {"@type": "Thing", "name": guide["eyebrow"]},
                        "author": {"@id": f"{site_url}/#organization"},
                        "publisher": {"@id": f"{site_url}/#organization"},
                        "isPartOf": {"@id": f"{site_url}/#website"},
                        "potentialAction": {
                            "@type": "ReadAction",
                            "target": practice_url,
                        },
                    },
                ]
            )
            if guide.get("faqs"):
                graph.append(
                    {
                        "@type": "FAQPage",
                        "@id": f"{canonical_url}#faq",
                        "mainEntity": [
                            {
                                "@type": "Question",
                                "name": question,
                                "acceptedAnswer": {
                                    "@type": "Answer",
                                    "text": answer,
                                },
                            }
                            for question, answer in guide["faqs"]
                        ],
                    }
                )
    elif view_name == "pages:module-guide":
        assessment_slug = request.resolver_match.kwargs.get(
            "assessment_guide_slug",
            "",
        )
        module_slug = request.resolver_match.kwargs.get(
            "module_guide_slug",
            "",
        )
        resolved = resolve_module_guide(assessment_slug, module_slug)
        if resolved:
            guide, module = resolved
            assessment_guide_url = (
                f"{site_url}"
                f"{reverse('pages:assessment-guide', args=[assessment_slug])}"
            )
            graph.extend(
                [
                    {
                        "@type": "BreadcrumbList",
                        "@id": f"{canonical_url}#breadcrumb",
                        "itemListElement": [
                            {
                                "@type": "ListItem",
                                "position": 1,
                                "name": "Practice Tests",
                                "item": f"{site_url}{reverse('pages:practice')}",
                            },
                            {
                                "@type": "ListItem",
                                "position": 2,
                                "name": guide["title"],
                                "item": assessment_guide_url,
                            },
                            {
                                "@type": "ListItem",
                                "position": 3,
                                "name": module["title"],
                                "item": canonical_url,
                            },
                        ],
                    },
                    {
                        "@type": "Article",
                        "@id": f"{canonical_url}#article",
                        "headline": module["title"],
                        "description": module["subtitle"],
                        "mainEntityOfPage": canonical_url,
                        "about": {"@type": "Thing", "name": guide["eyebrow"]},
                        "author": {"@id": f"{site_url}/#organization"},
                        "publisher": {"@id": f"{site_url}/#organization"},
                        "isPartOf": {"@id": f"{site_url}/#website"},
                    },
                ]
            )

    if view_name == "pages:employer-guide":
        from .models import EmployerPreparationGuide
        guide = EmployerPreparationGuide.objects.filter(slug=request.resolver_match.kwargs.get("slug"), is_published=True).first()
        if guide is not None:
            graph.extend([
                {"@type": "BreadcrumbList", "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "Employer guides", "item": f"{site_url}/employers/"},
                    {"@type": "ListItem", "position": 2, "name": guide.company, "item": canonical_url}]},
                {"@type": "Article", "@id": f"{canonical_url}#article", "headline": f"{guide.company} assessment and interview preparation",
                 "description": guide.summary, "mainEntityOfPage": canonical_url, "dateModified": guide.updated_at.isoformat(),
                 "author": {"@id": f"{site_url}/#organization"}, "publisher": {"@id": f"{site_url}/#organization"},
                 "citation": list(dict.fromkeys(source["url"] for section in guide.sections for source in section["sources"]))},
            ])

    return {
        "account_base": "business_base.html" if (request.GET.get("as") == "recruiter" or request.POST.get("account_type") == "recruiter" or str(request.GET.get("next", "")).startswith("/recruiter/")) else "base.html",
        "public_site_url": site_url,
        "seo_canonical_url": canonical_url,
        "analytics_conversion_events": conversion_events,
        "seo_robots_content": robots_content,
        "seo_social_image_url": (
            f"{site_url}/static/favicons/android-chrome-512x512.png"
        ),
        "seo_social_image_alt": "MindMetric psychometric test practice platform",
        "seo_schema_json": json.dumps(
            {
                "@context": "https://schema.org",
                "@graph": graph,
            },
            separators=(",", ":"),
        ),
        "google_site_verification": settings.GOOGLE_SITE_VERIFICATION,
        "google_analytics_measurement_id": (
            settings.GOOGLE_ANALYTICS_MEASUREMENT_ID
            if settings.IS_PRODUCTION
            and GA4_MEASUREMENT_ID_PATTERN.fullmatch(settings.GOOGLE_ANALYTICS_MEASUREMENT_ID)
            else ""
        ),
        "google_analytics_tenant_slug": getattr(getattr(request, "tenant", None), "slug", ""),
        "thomas_gia_blog_url": settings.THOMAS_GIA_BLOG_URL,
    }
