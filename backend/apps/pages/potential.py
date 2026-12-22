"""Self-contained cognitive screening forms, with symbol-based visual tasks."""
from copy import deepcopy
from random import Random
from uuid import uuid4

from backend.apps.assessments.quality import withdrawn_families
from backend.apps.assessments.services import _build_question_batch
from prepgia.question_types import semantic_question_signature

# Domain keys reuse the platform's existing tenant permissions and section scoring.
POTENTIAL_DOMAINS = {
    "shl_deductive": "Logical deduction",
    "shl_inductive": "Pattern discovery",
    "spatial_visualization": "Spatial reasoning",
    "number_speed_accuracy": "Numerical comparison",
    "perceptual_speed": "Visual attention",
}
POTENTIAL_QUESTIONS_PER_DOMAIN = 8
CORNERS = ("top_left", "top_right", "bottom_right", "bottom_left")
SHAPES = ("circle", "triangle", "diamond", "square", "star")


def visual_challenge(section, difficulty, seed):
    """Use geometric marks instead of script-specific letters; no answer flags in exhibits."""
    rng = Random(seed)
    count = {"easy": 2, "medium": 3, "hard": 4}[difficulty]
    marks = [
        {"position": position, "shape": shape, "filled": rng.choice((True, False))}
        for position, shape in zip(rng.sample(CORNERS, count), rng.sample(SHAPES, count))
    ]
    if section == "spatial_visualization":
        turns = rng.choice((1, 2, 3))
        rotations = [
            [{**mark, "position": CORNERS[(CORNERS.index(mark["position"]) + turn) % 4]} for mark in marks]
            for turn in range(4)
        ]
        target = rotations[turns]
        choices = rotations
        prompt = f"Imagine turning the positions of the symbols {turns * 90} degrees clockwise. Which diagram shows where they will be? Keep each symbol's shape and fill the same."
        explanation = "Move every symbol the stated number of corners clockwise without changing its type or fill."
    else:
        target = marks
        fill_changed = deepcopy(marks)
        fill_changed[0]["filled"] = not marks[0]["filled"]
        shape_changed = deepcopy(marks)
        shape_changed[0]["shape"] = rng.choice([shape for shape in SHAPES if shape != marks[0]["shape"]])
        position_changed = deepcopy(marks)
        position_changed[0]["position"], position_changed[1]["position"] = marks[1]["position"], marks[0]["position"]
        choices = [target, fill_changed, shape_changed, position_changed]
        prompt = "Which diagram matches the reference exactly? Compare each symbol's position, shape and fill."
        explanation = "Only one diagram preserves all three properties of every symbol."
    rng.shuffle(choices)
    options = [{"value": label, "shape": "symbol_box", "marks": choice} for label, choice in zip("ABCD", choices)]
    answer = next(option["value"] for option in options if option["marks"] == target)
    return {
        "section_type": section, "difficulty": difficulty, "seed": seed,
        "payload": {
            "question_id": str(uuid4()), "section_type": section,
            "prompt": {"instruction": "Use the reference diagram.", "question": prompt, "stimulus": [{"shape": "symbol_box", "marks": marks}], "explanation": explanation},
            "options": [option["value"] for option in options], "option_visuals": options,
            "metadata": {"difficulty": difficulty, "subtype": "potential_symbol_comparison", "potential_visual": True, "generator_version": 1},
        },
        "correct_answer": {"answer": answer},
    }


def build_potential_form(seed):
    questions = []
    for section in POTENTIAL_DOMAINS:
        if section not in {"spatial_visualization", "perceptual_speed"}:
            questions.extend(_build_question_batch(seed, section, "recruitment", POTENTIAL_QUESTIONS_PER_DOMAIN, "mixed"))
            continue
        if "potential_symbol_comparison" in withdrawn_families(section):
            raise ValueError("A cognitive potential question family is unavailable.")
        seen = set()
        for index in range(POTENTIAL_QUESTIONS_PER_DOMAIN):
            difficulty = ("easy", "medium", "medium", "hard")[index % 4]
            for retry in range(100):
                item = visual_challenge(section, difficulty, f"{seed}:{section}:{index}:{retry}")
                signature = semantic_question_signature(item["payload"])
                if signature not in seen:
                    seen.add(signature)
                    questions.append(item)
                    break
            else:
                raise ValueError("Could not build distinct cognitive potential questions.")
    return questions
