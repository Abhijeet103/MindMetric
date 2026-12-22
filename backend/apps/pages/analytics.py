"""Consent-gated GA events emitted from successful application actions."""
from uuid import uuid4


SESSION_EVENTS = "mindmetric_conversion_events"


def queue_conversion(request, name, *, event_id=None, **parameters):
    # Keep only event metadata. Never include email, answers, company or user IDs.
    session = getattr(request, "session", None)
    if session is None:
        return
    events = session.get(SESSION_EVENTS, [])
    event = {"name": name, "id": event_id or uuid4().hex, "parameters": parameters}
    if not any(item["id"] == event["id"] for item in events):
        session[SESSION_EVENTS] = [*events[-19:], event]


def take_conversions(request):
    session = getattr(request, "session", None)
    return session.pop(SESSION_EVENTS, []) if session is not None else []


def record_payment_conversion(subscription, amount=None, currency=""):
    from decimal import Decimal, InvalidOperation
    from .models import PaymentConversion

    try:
        amount = Decimal(str(amount)) if amount is not None else None
        if amount is not None and (not amount.is_finite() or amount < 0 or amount >= Decimal("10000000000")):
            amount = None
    except InvalidOperation:
        amount = None
    currency = str(currency or "").upper()
    if len(currency) != 3 or not currency.isalpha():
        currency, amount = "", None
    PaymentConversion.objects.get_or_create(subscription=subscription, defaults={"amount": amount, "currency": currency})


def payment_events(request):
    from datetime import timedelta
    from django.utils import timezone
    from .models import PaymentConversion

    if not getattr(getattr(request, "user", None), "is_authenticated", False):
        return []
    payments = PaymentConversion.objects.filter(subscription__user=request.user, subscription__tenant=getattr(request, "tenant", None),
                                                 confirmed_at__gte=timezone.now() - timedelta(days=7)).select_related("subscription")
    events = []
    for payment in payments:
        transaction_id = f"mm-payment-{payment.pk}"
        params = {"transaction_id": transaction_id, "payment_provider": payment.subscription.provider,
                  "items": [{"item_id": payment.subscription.plan_code, "item_name": "MindMetric preparation pass", "quantity": 1}]}
        if payment.amount is not None and payment.currency:
            params.update(value=float(payment.amount), currency=payment.currency)
            params["items"][0]["price"] = float(payment.amount)
        events.append({"name": "purchase", "id": transaction_id, "parameters": params})
    return events


def queue_attempt_completion(request, attempt):
    from backend.apps.assessments.models import AttemptStatus, AttemptMode

    if attempt.status == AttemptStatus.COMPLETED:
        name = "full_test_complete" if attempt.mode == AttemptMode.FULL_TEST else "section_test_complete"
        queue_conversion(request, name, event_id=f"attempt-complete-{attempt.pk}", assessment_type=attempt.assessment_type)
