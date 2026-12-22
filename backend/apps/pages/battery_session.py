"""Server-controlled presentation and observations shared by research and hiring sessions."""

from datetime import datetime, timedelta
from statistics import median

from django.utils import timezone

from .potential_v2 import DOMAINS, scored_count


def finish_battery(attempt, status):
    """Raw task accuracy only. Lessons, exposure time and browser signals carry no points."""
    if attempt.status != "active":
        return
    totals = {
        key: {"title": label, "correct": 0, "total": 0, "answered": 0}
        for key, label in DOMAINS.items()
    }
    for index, q in enumerate(attempt.questions):
        if q["payload"]["metadata"]["kind"] == "lesson":
            continue
        total = totals[q["section_type"]]
        total["total"] += 1
        if str(index) in attempt.answers:
            total["answered"] += 1
            total["correct"] += int(
                attempt.answers[str(index)] == str(q["correct_answer"]["answer"])
            )
    attempt.score = sum(total["correct"] for total in totals.values())
    attempt.section_scores = list(totals.values())
    attempt.status = status
    attempt.completed_at = timezone.now()
    attempt.save(update_fields=["score", "section_scores", "status", "completed_at"])


def initialize_step(attempt, now):
    state = dict(attempt.battery_state)
    if "index" not in state:
        state = {"index": 0, "observations": []}
    if state["index"] >= len(attempt.questions):
        finish_battery(attempt, "submitted")
        return state
    if "issued_at" not in state:
        q = attempt.questions[state["index"]]
        state.update(
            issued_at=now.isoformat(),
            phase="study" if q["payload"]["metadata"]["kind"] == "memory" else "answer",
        )
        if state["phase"] == "answer":
            state["response_at"] = now.isoformat()
        attempt.battery_state = state
        attempt.save(update_fields=["battery_state"])
    if state["phase"] == "study":
        q = attempt.questions[state["index"]]
        exposure_end = datetime.fromisoformat(state["issued_at"]) + timedelta(
            seconds=q["payload"]["metadata"]["exposure_seconds"]
        )
        if now >= exposure_end:
            state.update(phase="answer", response_at=now.isoformat())
            attempt.battery_state = state
            attempt.save(update_fields=["battery_state"])
    return state


def mark_resume(attempt):
    state = dict(attempt.battery_state)
    if attempt.status == "active" and "issued_at" in state:
        state["resumed"] = True
        if (
            attempt.questions[state["index"]]["payload"]["metadata"]["kind"] == "memory"
            and state.get("phase") == "study"
        ):
            state["study_interrupted"] = True
        attempt.battery_state = state
        attempt.save(update_fields=["battery_state"])


def battery_payload(attempt, url):
    now = timezone.now()
    if attempt.status == "active" and now >= attempt.deadline_at:
        finish_battery(attempt, "expired")
    state = initialize_step(attempt, now) if attempt.status == "active" else attempt.battery_state
    result = {
        "id": str(attempt.pk),
        "battery_version": 2,
        "status": attempt.status,
        "deadline": attempt.deadline_at.isoformat(),
        "server_now": now.isoformat(),
        "url": url,
        "answered": len(attempt.answers),
        "total": scored_count(attempt.questions),
    }
    if attempt.status != "active":
        return result
    index = state["index"]
    q = attempt.questions[index]
    prompt = q["payload"]["prompt"]
    meta = q["payload"]["metadata"]
    view = {
        "index": index,
        "domain": DOMAINS[q["section_type"]],
        "kind": meta["kind"],
        "phase": state["phase"],
    }
    if state["phase"] == "study":
        expiry = datetime.fromisoformat(state["issued_at"]) + timedelta(
            seconds=meta["exposure_seconds"]
        )
        view.update(
            question=(
                prompt["question"]
                if q["section_type"] == "working_memory"
                else "Study this row before it disappears."
            ),
            study=prompt["study"],
            reveal_at=expiry.isoformat(),
        )
    else:
        view.update(
            question=prompt["question"],
            options=q["payload"]["options"],
            stimulus=prompt.get("stimulus", []),
            stimulus_layout=prompt.get("stimulus_layout", "sequence"),
            option_visuals=q["payload"].get("option_visuals", []),
        )
    result["step"] = view
    return result


def advance_battery(attempt, data, url):
    """Call while holding a row lock. A duplicate action cannot change committed answers."""
    now = timezone.now()
    if attempt.status != "active" or now >= attempt.deadline_at:
        return battery_payload(attempt, url)
    state = initialize_step(attempt, now)
    if attempt.status != "active":
        return battery_payload(attempt, url)
    action = data.get("action")
    if action == "refresh":
        if (
            data.get("index") == state["index"]
            and data.get("interrupted") is True
            and attempt.questions[state["index"]]["payload"]["metadata"]["kind"] == "memory"
        ):
            state["study_interrupted"] = True
            attempt.battery_state = state
            attempt.save(update_fields=["battery_state"])
        return battery_payload(attempt, url)
    if action == "finish":
        finish_battery(attempt, "submitted")
        return battery_payload(attempt, url)
    if type(data.get("index")) is not int or data["index"] < 0:
        raise ValueError("A valid step index is required.")
    if data["index"] < state["index"]:
        return battery_payload(attempt, url)
    if data["index"] != state["index"]:
        raise ValueError("Complete the current step first.")
    if state["phase"] == "study":
        raise ValueError("Wait until the study display ends.")
    q = attempt.questions[state["index"]]
    kind = q["payload"]["metadata"]["kind"]
    if kind == "lesson":
        if action != "continue":
            raise ValueError("Continue after reading the lesson.")
    elif action == "answer":
        answer = data.get("answer")
        if not isinstance(answer, str) or answer not in q["payload"]["options"]:
            raise ValueError("Select an offered answer.")
        attempt.answers = {**attempt.answers, str(state["index"]): answer}
    elif action != "skip":
        raise ValueError("Choose an answer or skip this question.")
    max_client_ms = 4 * 60 * 60 * 1000
    client_ms = data.get("response_ms")
    if type(client_ms) is not int or not 0 <= client_ms <= max_client_ms:
        client_ms = None
    observation = {
        "index": state["index"],
        "action": action,
        "response_ms_server": max(
            0, round((now - datetime.fromisoformat(state["response_at"])).total_seconds() * 1000)
        ),
        "response_ms_client": client_ms,
        "study_ms_server": max(
            0,
            round(
                (
                    datetime.fromisoformat(state["response_at"])
                    - datetime.fromisoformat(state["issued_at"])
                ).total_seconds()
                * 1000
            ),
        ),
        "interrupted": data.get("interrupted") is True,
        "study_interrupted": state.get("study_interrupted", False),
        "resumed": state.get("resumed", False),
    }
    attempt.battery_state = {
        "index": state["index"] + 1,
        "observations": [*state["observations"], observation],
    }
    attempt.save(update_fields=["battery_state", "answers"])
    return battery_payload(attempt, url)


def research_breakdown(attempt):
    """Summarize observed task phases without inventing a calibrated ability score."""
    rows = {}
    observations = {obs["index"]: obs for obs in attempt.battery_state.get("observations", [])}
    for index, q in enumerate(attempt.questions):
        meta = q["payload"]["metadata"]
        if meta["kind"] == "lesson":
            continue
        domain = q["section_type"]
        group = (
            meta.get("phase")
            if domain == "learning_ability"
            else (
                meta.get("condition")
                if domain == "cognitive_flexibility"
                else meta.get("subtype") if domain == "visual_attention" else ""
            )
        )
        if not group:
            continue
        key = (domain, group)
        row = rows.setdefault(
            key,
            {
                "domain": DOMAINS[domain],
                "group": group.replace("_", " ").capitalize(),
                "correct": 0,
                "answered": 0,
                "total": 0,
                "times": [],
            },
        )
        row["total"] += 1
        if str(index) in attempt.answers:
            row["answered"] += 1
            row["correct"] += int(attempt.answers[str(index)] == str(q["correct_answer"]["answer"]))
            obs = observations.get(index, {})
            if (
                obs.get("response_ms_client") is not None
                and not obs.get("interrupted")
                and not obs.get("study_interrupted")
                and not obs.get("resumed")
            ):
                row["times"].append(obs["response_ms_client"])
    for row in rows.values():
        timings = row.pop("times")
        row["median_ms"] = round(median(timings)) if timings else None
        row["timing_n"] = len(timings)
    return list(rows.values())
