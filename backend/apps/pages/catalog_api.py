"""Public, anonymous catalogue for the embedded practice guide."""
import json
from copy import copy
from pathlib import Path

from django.contrib.auth.models import AnonymousUser
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .views import _build_practice_assessment_cards


@require_GET
@never_cache
def practice_catalog(request):
    # Render exactly the public track names. Never read the visitor's waitlist or scores.
    public_request = copy(request)
    public_request.user = AnonymousUser()
    tracks = [
        card["title"]
        for card in _build_practice_assessment_cards(public_request)
        if card["can_open"]
    ]
    return JsonResponse({"tracks": tracks, "count": len(tracks)})


@require_GET
def public_reads(request):
    manifest = Path(__file__).with_name("public_reads.json")
    response = JsonResponse(json.loads(manifest.read_text(encoding="utf-8")), safe=False)
    response["Access-Control-Allow-Origin"] = "*"
    response["Cache-Control"] = "public, max-age=60"
    return response
