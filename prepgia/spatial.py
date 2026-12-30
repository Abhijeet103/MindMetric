"""Original angular figures on a 100-unit square, with no reflection symmetry."""

FIGURES = {
    "elbow": [(24, 16), (24, 84), (72, 84)],
    "step": [(18, 20), (18, 52), (58, 52), (58, 80), (82, 80)],
    "hook": [(24, 16), (24, 82), (76, 82), (76, 50)],
    "flag": [(26, 84), (26, 16), (76, 16), (60, 44), (26, 44)],
    "bolt": [(78, 18), (22, 18), (46, 52), (20, 80), (66, 80)],
    "key": [(18, 82), (18, 18), (58, 18), (58, 56), (82, 56), (82, 32)],
    "kite": [(22, 82), (22, 42), (52, 14), (80, 42), (52, 68), (22, 42)],
    "coil": [(58, 56), (58, 40), (36, 40), (36, 76), (82, 76), (82, 16), (16, 16)],
}


def turn(points, degrees, mirror=False):
    result = []
    for x, y in points:
        if mirror:
            x = 100 - x
        for _ in range((degrees % 360) // 90):
            x, y = 100 - y, x
        result.append((x, y))
    return result


def display_pairs(pairs):
    """Send geometry, not the match flags. Old saved questions use letter SVGs."""
    result = []
    for pair in pairs:
        if "figure" not in pair:
            result.append(pair)
            continue
        top = turn(FIGURES[pair["figure"]], pair["orientation"])
        bottom = turn(top, pair["rotation"], mirror=not pair["same"])
        result.append({"top": top, "bottom": bottom, "rotation": pair["rotation"]})
    return result
