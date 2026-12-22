"""Experimental, versioned cognitive battery. All items are original and self-contained."""

from copy import deepcopy
from itertools import permutations
from random import Random
from uuid import NAMESPACE_URL, uuid5

from backend.apps.assessments.quality import withdrawn_families

VERSION = 2
DOMAINS = {
    "fluid_reasoning": "Fluid reasoning",
    "learning_ability": "Learning ability",
    "working_memory": "Working memory",
    "cognitive_flexibility": "Cognitive flexibility",
    "spatial_reasoning": "Spatial reasoning",
    "critical_reasoning": "Critical reasoning",
    "problem_solving": "Unfamiliar problem-solving",
    "visual_attention": "Visual attention",
}
ITEMS_PER_DOMAIN = 8
SYMBOLS = ("●", "■", "▲", "◆", "☆", "○", "□", "△", "◇", "★")
POSITIONS = ("top_left", "top_right", "bottom_right", "bottom_left")
SHAPES = ("circle", "triangle", "square", "diamond", "star")


def sequence(values):
    return "  ".join(values)


def alternatives(target, rng):
    """Use near misses rather than implausibly unrelated distractors."""
    target = tuple(target)
    wrong = set()
    for index in range(len(target) - 1):
        variation = list(target)
        variation[index], variation[index + 1] = variation[index + 1], variation[index]
        wrong.add(tuple(variation))
    wrong.update((target[::-1], target[1:] + target[:1], target[-1:] + target[:-1]))
    wrong.discard(target)
    return [sequence(target), *[sequence(value) for value in rng.sample(sorted(wrong), 3)]]


def item(
    domain,
    family,
    seed,
    prompt,
    options=(),
    answer=None,
    *,
    difficulty="medium",
    kind="question",
    phase="",
    condition="",
    study="",
    exposure_seconds=0,
):
    rng = Random(seed)
    choices = list(options)
    rng.shuffle(choices)
    if kind != "lesson" and (len(choices) != 4 or len(set(choices)) != 4 or answer not in choices):
        raise ValueError(f"Invalid alternatives for {domain}/{family}")
    return {
        "section_type": domain,
        "difficulty": difficulty,
        "payload": {
            "question_id": str(uuid5(NAMESPACE_URL, "mindmetric-v2:" + seed)),
            "prompt": {"question": prompt, "study": study},
            "options": choices,
            "metadata": {
                "battery_version": VERSION,
                "subtype": family,
                "kind": kind,
                "phase": phase,
                "condition": condition,
                "exposure_seconds": exposure_seconds,
            },
        },
        "correct_answer": {"answer": answer},
    }


def diagram_item(
    domain,
    family,
    seed,
    question,
    reference,
    choices,
    correct,
    *,
    difficulty="medium",
    condition="",
):
    rng = Random(seed)
    # The serialized visual content has no correctness marker. Labels follow display position.
    all_choices = list(choices)
    rng.shuffle(all_choices)
    if (
        len(
            {
                str(sorted((m["position"], m["shape"], m["filled"]) for m in spec))
                for spec in all_choices
            }
        )
        != 4
    ):
        raise ValueError("Visual alternatives must be distinct")
    visuals = [
        {"value": letter, "shape": "symbol_box", "marks": marks}
        for letter, marks in zip("ABCD", all_choices)
    ]
    answer = next(v["value"] for v in visuals if v["marks"] == correct)
    result = item(
        domain,
        family,
        seed,
        question,
        list("ABCD"),
        answer,
        difficulty=difficulty,
        condition=condition,
    )
    result["payload"]["options"] = list("ABCD")
    result["payload"]["option_visuals"] = visuals
    result["payload"]["prompt"]["stimulus"] = [{"shape": "symbol_box", "marks": reference}]
    return result


def fluid(seed, index, difficulty):
    rng = Random(seed)
    if index % 4 == 0:
        # Infer relations from two examples using a new set of symbols.
        a, b, c, d, e, f = rng.sample(SYMBOLS, 6)
        order = rng.choice(((1, 2, 0), (2, 0, 1), (2, 1, 0), (1, 0, 2)))

        def transform(values):
            return tuple(values[i] for i in order)

        target = transform((d, e, f))
        return item(
            "fluid_reasoning",
            "relational_analogy",
            seed,
            f"{sequence((a, b, c))} → {sequence(transform((a, b, c)))}\n{sequence((c, a, b))} → {sequence(transform((c, a, b)))}\n{sequence((d, e, f))} → ?\nWhich sequence follows the same rule?",
            alternatives(target, rng),
            sequence(target),
            difficulty=difficulty,
        )
    if index % 4 == 1:
        # Rows fix the shape, columns fix count, and fill alternates in both directions.
        shapes = rng.sample([("●", "○"), ("■", "□"), ("▲", "△"), ("◆", "◇"), ("★", "☆")], 3)
        counts = rng.sample([1, 2, 3, 4], 3)
        missing_row, missing_col = rng.randrange(3), rng.randrange(3)

        def cell(row, col):
            return shapes[row][(row + col) % 2] * counts[col]

        grid = [
            " | ".join(
                "?" if (r, c) == (missing_row, missing_col) else cell(r, c) for c in range(3)
            )
            for r in range(3)
        ]
        target = cell(missing_row, missing_col)
        shape_pair = shapes[missing_row]
        fill = (missing_row + missing_col) % 2
        choices = [
            target,
            shape_pair[1 - fill] * counts[missing_col],
            shape_pair[fill] * counts[(missing_col + 1) % 3],
            shapes[(missing_row + 1) % 3][fill] * counts[missing_col],
        ]
        return item(
            "fluid_reasoning",
            "symbol_matrix",
            seed,
            "Complete the grid using the relationships in both directions.\n" + "\n".join(grid),
            choices,
            target,
            difficulty=difficulty,
        )
    if index % 4 == 2:
        # Infer a composition of two unfamiliar position rules from examples.
        order = rng.choice(((2, 0, 3, 1), (3, 1, 0, 2), (1, 3, 2, 0), (2, 3, 0, 1)))

        def transform(values):
            return tuple(values[i] for i in order)

        example = tuple(rng.sample(SYMBOLS, 4))
        other = tuple(rng.sample(SYMBOLS, 4))
        new = tuple(rng.sample(SYMBOLS, 4))
        target = transform(new)
        return item(
            "fluid_reasoning",
            "composed_analogy",
            seed,
            f"Find the same transformation in both examples.\n{sequence(example)} → {sequence(transform(example))}\n{sequence(other)} → {sequence(transform(other))}\n{sequence(new)} → ?",
            alternatives(target, rng),
            sequence(target),
            difficulty=difficulty,
        )
    # Transfer an equality structure across completely different symbols.
    structures = ((0, 1, 0, 2, 0), (0, 1, 2, 1, 0), (0, 1, 1, 2, 0), (0, 1, 2, 0, 2))
    selected = rng.randrange(len(structures))
    symbols = rng.sample(SYMBOLS, 9)

    def denote(structure, symbols):
        return sequence([symbols[i] for i in structure])

    examples = [denote(structures[selected], symbols[i : i + 3]) for i in (0, 3)]
    choices = [denote(p, symbols[6:]) for p in structures]
    return item(
        "fluid_reasoning",
        "structural_classification",
        seed,
        "The two examples share the same relationships between positions. Which new row has that same structure?\n"
        + "\n".join(examples),
        choices,
        choices[selected],
        difficulty=difficulty,
    )


def operate(values, machine):
    if machine == "A":
        return values[1:] + values[:1]
    return values[::-1]


def learning(seed, index, difficulty):
    rng = Random(seed)
    original = tuple(rng.sample(SYMBOLS, 4 if index < 5 else 5))
    machine = "A" if index % 2 == 0 else "B"
    phase = "baseline" if index < 2 else ("near_transfer" if index < 5 else "far_transfer")
    if phase == "baseline":
        example = tuple(rng.sample([v for v in SYMBOLS if v not in original], 4))
        target = operate(original, machine)
        prompt = f"Machine {machine}\nExample: {sequence(example)} → {sequence(operate(example, machine))}\nNew input: {sequence(original)}\nPredict the output using the example."
    elif phase == "near_transfer":
        target = operate(original, machine)
        # Rules were demonstrated just before these trials, with fresh symbols here.
        prompt = f"Machine {machine}\nInput: {sequence(original)}\nApply the rule from the lesson. What is the output?"
    else:
        second = "B" if machine == "A" else "A"
        target = operate(operate(original, machine), second)
        prompt = f"Input: {sequence(original)}\nIt passes through machine {machine}, then machine {second}. What is the final output?"
    return item(
        "learning_ability",
        "machine_transfer",
        seed,
        prompt,
        alternatives(target, rng),
        sequence(target),
        difficulty=difficulty,
        phase=phase,
    )


def memory(seed, index, difficulty):
    rng = Random(seed)
    symbols = tuple(rng.sample(SYMBOLS, 3 + index // 2))
    mode = index % 4
    if mode == 0:
        target, task = symbols, "Recall the symbols in the order shown."
    elif mode == 1:
        target, task = symbols[::-1], "Recall the symbols in reverse order."
    elif mode == 2:
        target, task = symbols[1:] + symbols[:1], "Move the first remembered symbol to the end."
    else:
        target, task = (
            symbols[::2] + symbols[1::2],
            "Recall the symbols in odd-numbered positions first, then the even-numbered positions. Count from one.",
        )
    return item(
        "working_memory",
        ("forward", "backward", "rotation", "reorder")[mode],
        seed,
        task,
        alternatives(target, rng),
        sequence(target),
        difficulty=difficulty,
        kind="memory",
        study=sequence(symbols),
        exposure_seconds=8,
    )


def mark(shape, filled, position="center"):
    return {"shape": shape, "filled": filled, "position": position}


def flexibility(seed, index, difficulty, rule, previous):
    rng = Random(seed)
    shape, other, third, fourth = rng.sample(SHAPES, 4)
    filled = bool(rng.randrange(2))
    reference = [mark(shape, filled)]
    shape_match = [mark(shape, not filled)]
    fill_match = [mark(other, filled)]
    distractors = [[mark(third, not filled)], [mark(fourth, not filled)]]
    if rule == "shape":
        target, description = (
            shape_match,
            "SHAPE rule — choose the same shape. Ignore whether it is filled.",
        )
    else:
        target, description = (
            fill_match,
            "FILL rule — choose the same filled or outline appearance. Ignore the shape.",
        )
    condition = "initial" if previous is None else ("switch" if rule != previous else "repeat")
    return diagram_item(
        "cognitive_flexibility",
        "cued_rule_switch",
        seed,
        description,
        reference,
        [shape_match, fill_match, *distractors],
        target,
        difficulty=difficulty,
        condition=condition,
    )


def spatial(seed, index, difficulty):
    rng = Random(seed)
    positions = rng.sample(POSITIONS, 3 if index < 4 else 4)
    reference = [
        mark(shape, bool(rng.randrange(2)), pos)
        for shape, pos in zip(rng.sample(SHAPES, len(positions)), positions)
    ]
    transforms = (
        (1, 2, 3, 0),
        (3, 0, 1, 2),
        (2, 3, 0, 1),
        (1, 0, 3, 2),
        (3, 2, 1, 0),
        (0, 1, 2, 3),
    )
    names = ("one corner clockwise", "one corner counterclockwise", "two corners (a half turn)")

    def mapped(mapping):
        return [
            {**m, "position": POSITIONS[mapping[POSITIONS.index(m["position"])]]} for m in reference
        ]

    if index in {3, 7}:
        rotation = transforms[0 if index == 3 else 1]
        reflection = transforms[3 if index == 3 else 4]
        target = mapped(tuple(reflection[rotation[i]] for i in range(4)))
        reverse = mapped(tuple(rotation[reflection[i]] for i in range(4)))
        question = f"First move each symbol {names[0 if index==3 else 1]}, then mirror its position {'left to right' if index==3 else 'top to bottom'}. Keep its shape and fill unchanged. Which diagram results?"
        return diagram_item(
            "spatial_reasoning",
            "composed_transform",
            seed,
            question,
            reference,
            [target, reverse, mapped(rotation), mapped(reflection)],
            target,
            difficulty=difficulty,
        )
    selected = index % 5
    chosen = [selected, *rng.sample([n for n in range(6) if n != selected], 3)]
    if selected < 3:
        question = (
            "Move each symbol "
            + names[selected]
            + ". Keep its shape and fill unchanged. Which diagram results?"
        )
    else:
        question = (
            "Reflect positions across the "
            + ("vertical" if selected == 3 else "horizontal")
            + " centre line, keeping each symbol's shape and fill unchanged. Which diagram results?"
        )
    return diagram_item(
        "spatial_reasoning",
        ("rotate" if selected < 3 else "reflect"),
        seed,
        question,
        reference,
        [mapped(transforms[i]) for i in chosen],
        mapped(transforms[selected]),
        difficulty=difficulty,
    )


def critical(seed, index, difficulty):
    rng = Random(seed)
    a, b, c = rng.sample(["K", "L", "M", "N", "P", "Q", "R"], 3)
    n = rng.randint(12, 24)
    if index % 4 == 0:
        prompt = f"Every tile labelled {a} also has label {b}. Some tiles labelled {b} have label {c}. Which conclusion is guaranteed by these facts?"
        choices = [
            f"Every {a} tile has label {b}.",
            f"Every {b} tile has label {a}.",
            f"Every {a} tile has label {c}.",
            f"No {a} tile has label {c}.",
        ]
    elif index % 4 == 1:
        prompt = f"A box has {n} marked objects. Exactly {n//2} are circles. Nothing is stated about the remaining shapes. Which claim is supported?"
        choices = [
            f"There are {n-n//2} objects that are not circles.",
            "The remaining objects are all squares.",
            "More than half of the objects are circles.",
            "All objects are identical.",
        ]
    elif index % 4 == 2:
        prompt = f"Two groups tried different instructions. Group {a} had {n} correct answers; Group {b} had {n+3}. The groups also had different numbers of attempts. What evidence is needed to compare their proportion correct?"
        choices = [
            "The total number of attempts in each group.",
            "The median number correct per participant.",
            "The number of participants per group regardless of attempts.",
            "The average time spent per attempt.",
        ]
    else:
        prompt = f"A test device changed both its input size and its temperature. It then produced more output. Which next test best isolates the effect of input size?"
        choices = [
            "Change input size while holding temperature constant.",
            "Change both input size and temperature in the opposite direction.",
            "Repeat the test at the new size and new temperature.",
            "Hold the input size constant and change temperature.",
        ]
    return item(
        "critical_reasoning",
        ("deduction", "evidence_bounds", "denominator", "causal_control")[index % 4],
        seed,
        prompt,
        choices,
        choices[0],
        difficulty=difficulty,
    )


def problem(seed, index, difficulty):
    rng = Random(seed)
    if index % 4 == 0:
        costs = rng.sample(range(3, 19), 4)
        times = rng.sample(range(2, 12), 4)
        # One cheapest option may be infeasible; solve the two constraints together.
        limit = sorted(times)[2]
        legal = [i for i, t in enumerate(times) if t <= limit]
        rows = [
            f"{label}: {cost} tokens, {time} time units"
            for label, cost, time in zip("ABCD", costs, times)
        ]
        options = list("ABCD")
        answer = options[min(legal, key=lambda i: costs[i])]
        prompt = (
            f"Choose the path that uses the fewest tokens and arrives within {limit} time units.\n"
            + "\n".join(rows)
        )
    elif index % 4 == 1:
        sizes = rng.sample(range(2, 12), 4)
        unique = {}
        for i, j in permutations(range(4), 2):
            if i < j:
                unique.setdefault(sizes[i] + sizes[j], (i, j))
        chosen = rng.sample(list(unique), 4)
        capacity = rng.randint(min(chosen), max(chosen))
        legal = [total for total in chosen if total <= capacity]
        options = [f"{chr(65+unique[total][0])} + {chr(65+unique[total][1])}" for total in chosen]
        answer = options[chosen.index(max(legal))]
        prompt = f"A container holds at most {capacity} units. Items A, B, C and D use {', '.join(map(str, sizes))} units. Choose the offered pair that fills the container most without exceeding capacity."
    elif index % 4 == 2:
        a, b = rng.sample(range(2, 9), 2)

        def calculate(order):
            number = 1
            for step in order:
                if step == "A":
                    number += a
                elif step == "B":
                    number *= 2
                else:
                    number -= b
            return number

        unique = {}
        for order in permutations("ABC"):
            unique.setdefault(calculate(order), order)
        chosen = rng.sample(list(unique), 4)
        goal = rng.choice(chosen)
        options = [sequence(unique[n]) for n in chosen]
        answer = options[chosen.index(goal)]
        prompt = f"Start at 1. Operation A adds {a}, B doubles the current value, C subtracts {b}. Use each operation exactly once. Which offered sequence ends at {goal}?"
    else:
        a, b, c, d = rng.sample(list("ABCD"), 4)

        def allowed(order):
            return (
                order.index(a) < order.index(b)
                and order.index(c) < order.index(d)
                and abs(order.index(a) - order.index(d)) > 1
            )

        possible = list(permutations("ABCD"))
        legal = [o for o in possible if allowed(o)]
        wrong = [o for o in possible if not allowed(o)]
        selected = rng.choice(legal)
        options = [sequence(o) for o in [selected, *rng.sample(wrong, 3)]]
        answer = sequence(selected)
        prompt = f"Press each of four buttons once. {a} must precede {b}; {c} must precede {d}; {a} and {d} may not be adjacent. Which offered order satisfies all three rules?"
    return item(
        "problem_solving",
        ("constrained_cost", "capacity_choice", "operation_composition", "constraint_plan")[
            index % 4
        ],
        seed,
        prompt,
        options,
        answer,
        difficulty=difficulty,
    )


def attention(seed, index, difficulty):
    rng = Random(seed)
    if index % 4 == 0:
        # Search for a target among perceptually related distractors.
        target, distractor, other = rng.sample(SYMBOLS, 3)
        count = rng.randint(2, 6)
        values = [target] * count + [rng.choice([distractor, other]) for _ in range(16 - count)]
        rng.shuffle(values)
        wrong = rng.sample([n for n in range(max(0, count - 3), count + 4) if n != count], 3)
        choices = [str(x) for x in [count, *wrong]]
        rows = "\n".join(sequence(values[i : i + 4]) for i in range(0, len(values), 4))
        return item(
            "visual_attention",
            "target_search",
            seed,
            f"Count only {target} in the array.\n{rows}",
            choices,
            str(count),
            difficulty=difficulty,
        )
    if index % 4 == 1:
        target = rng.choice(SHAPES)
        count = rng.randrange(4)
        target_positions = set(rng.sample(POSITIONS, count))
        marks = [
            (
                mark(target, True, p)
                if p in target_positions
                else (
                    mark(rng.choice(SHAPES), False, p)
                    if rng.randrange(2)
                    else mark(rng.choice([shape for shape in SHAPES if shape != target]), True, p)
                )
            )
            for p in POSITIONS
        ]
        choices = [str(n) for n in range(4)]
        result = item(
            "visual_attention",
            "feature_conjunction",
            seed,
            f"Count the FILLED {target} symbols only. Ignore outlines and any other shape.",
            choices,
            str(count),
            difficulty=difficulty,
        )
        result["payload"]["prompt"]["stimulus"] = [{"shape": "symbol_box", "marks": marks}]
        return result
    if index % 4 == 2:
        ref = tuple(rng.sample(SYMBOLS, 6 + index // 4))
        target = sequence(ref)
        return item(
            "visual_attention",
            "exact_match",
            seed,
            f"Which row matches this reference in every position?\n{target}",
            alternatives(ref, rng),
            target,
            difficulty=difficulty,
        )
    ref = tuple(rng.sample(SYMBOLS, 5))
    changes = list(ref)
    position = rng.randrange(4)
    changes[position], changes[position + 1] = changes[position + 1], changes[position]
    choices = [f"Positions {n+1} and {n+2}" for n in range(4)]
    return item(
        "visual_attention",
        "change_detection",
        seed,
        f"Compare this row to the studied row. Which adjacent positions exchanged places?\n{sequence(changes)}",
        choices,
        choices[position],
        difficulty=difficulty,
        kind="memory",
        study=sequence(ref),
        exposure_seconds=6,
    )


GENERATORS = {
    "fluid_reasoning": fluid,
    "learning_ability": learning,
    "working_memory": memory,
    "spatial_reasoning": spatial,
    "critical_reasoning": critical,
    "problem_solving": problem,
    "visual_attention": attention,
}


def build_battery(seed):
    """Build the fixed staged form. Lessons are excluded from raw accuracy."""
    steps = []
    # Alternating cues with repeat controls; order is fixed within each form.
    rules = ("shape", "shape", "fill", "shape", "shape", "fill", "fill", "shape")
    for domain in DOMAINS:
        unavailable = withdrawn_families(domain)
        for index in range(ITEMS_PER_DOMAIN):
            if domain == "learning_ability" and index == 2:
                steps.append(
                    item(
                        domain,
                        "worked_lesson",
                        f"{seed}:{domain}:lesson",
                        "Learn these two machines.\nA moves the first symbol to the end. Example: ●  ■  ▲  ◆ → ■  ▲  ◆  ●.\nB reverses the sequence. Example: ●  ■  ▲  ◆ → ◆  ▲  ■  ●.\nLater questions use new symbols. You can study this lesson before continuing.",
                        kind="lesson",
                        phase="training",
                    )
                )
            difficulty = ("easy", "medium", "medium", "hard")[index % 4]
            key = f"{seed}:{domain}:{index}"
            if domain == "cognitive_flexibility":
                q = flexibility(
                    key, index, difficulty, rules[index], rules[index - 1] if index else None
                )
            else:
                q = GENERATORS[domain](key, index, difficulty)
            if q["payload"]["metadata"]["subtype"] in unavailable:
                raise ValueError("A battery family is unavailable for independent review")
            steps.append(q)
    return steps


def scored_count(questions):
    return sum(q["payload"]["metadata"].get("kind") != "lesson" for q in questions)
