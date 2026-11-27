"""Educational overlays and the White-perspective history strip in the broadcast rail."""

import math
import textwrap
import chess

TEAL = "#90ded2"
GOLD = "#efbf78"
RED = "#ff947d"
WHITE = "#f2edde"
DIM = "#afc3cc"
INK = "#101e29"


def score_label(score):
    if "cp_white" in score:
        return f"{score['cp_white']/100:+.2f}"
    if "mate_for" in score:
        return f"{score['mate_for'].title()} mates in {score['moves']}"
    return {"white_win": "White wins", "black_win": "Black wins", "draw": "Draw"}[
        score["terminal"]
    ]


def ordinate(score):
    if "cp_white" in score:
        return 0.83 * math.tanh(score["cp_white"] / 330)
    if "mate_for" in score:
        return 1 if score["mate_for"] == "white" else -1
    return {"white_win": 1, "black_win": -1, "draw": 0}[score["terminal"]]


def history_strip(draw, history, critical, index, progress, font):
    left, right, mid = 968, 1806, 839
    last = min(index, len(history) - 1)
    draw.text(
        (left, 752), "GAME EVALUATION   /   WHITE PERSPECTIVE", font=font(20), fill=DIM
    )
    score = history[last if progress >= 1 else max(0, last - 1)]
    draw.text((right, 752), score_label(score), font=font(24), fill=WHITE, anchor="ra")
    draw.line((left, mid, right, mid), fill="#425c68", width=2)

    def point(i):
        return left + (right - left) * i / max(
            1, len(history) - 1
        ), mid - 50 * ordinate(history[i])

    points = [point(i) for i in range(last + 1)]
    if last and progress < 1:
        a, b = points[-2:]
        points[-1] = tuple(x + (y - x) * progress for x, y in zip(a, b))
    if len(points) > 1:
        draw.line(points, fill=TEAL, width=4)
    for i, (x, y) in enumerate(points):
        if i == last and progress < 1:
            continue
        if "mate_for" in history[i]:
            draw.polygon([(x, y - 6), (x + 6, y + 4), (x - 6, y + 4)], fill=GOLD)
        elif i in critical:
            draw.ellipse((x - 4, y - 4, x + 4, y + 4), fill=GOLD)
    draw.text(
        (left, 903),
        "Dot  ·  critical decision       Triangle  ·  forced mate reported by engine",
        font=font(17),
        fill=DIM,
        anchor="lm",
    )


def diagram(draw, overlay, progress, center, size):
    data = overlay["diagram"]
    kind = data["kind"]
    color = (
        RED
        if kind
        in ("attack", "legal_capture", "fork", "skewer", "discovery", "king_safety")
        else TEAL
    )
    if kind in ("pin", "pawn_structure", "comparison"):
        color = GOLD
    pts = [center(chess.parse_square(s)) for s in data["squares"]]
    if not pts:
        return
    for x, y in pts[:3]:
        r = size * 0.43
        draw.rounded_rectangle(
            (x - r, y - r, x + r, y + r), radius=9, outline=color, width=4
        )
    if kind in ("piece", "highlight", "material", "pawn_structure"):
        return
    for (x, y), (a, b) in zip(pts, pts[1:]):
        if kind in ("fork", "control", "king_safety"):
            x, y = pts[0]
        if kind == "king_safety":
            x, y, a, b = a, b, x, y
        dx, dy = a - x, b - y
        length = math.hypot(dx, dy)
        if not length:
            continue
        ux, uy = dx / length, dy / length
        start = (x + 19 * ux, y + 19 * uy)
        ex, ey = x + (length - 20) * ux * progress, y + (length - 20) * uy * progress
        if progress < 0.25:
            continue
        draw.line((*start, ex, ey), fill=color, width=6)
        draw.polygon(
            [
                (ex, ey),
                (ex - 18 * ux + 8 * uy, ey - 18 * uy - 8 * ux),
                (ex - 18 * ux - 8 * uy, ey - 18 * uy + 8 * ux),
            ],
            fill=color,
        )


def rail(draw, scene, board, view, overlay, countdown, font, fit):
    x = 965
    e = scene["events"][0]
    if scene.get("line_label"):
        draw.rectangle((x, 103, 1820, 173), fill=INK)
        tag = (
            scene["line_label"]
            if e["kind"] != "restore"
            else "Return to the actual game"
        )
        draw.text((x, 142), tag.upper(), font=font(23), fill=GOLD, anchor="lm")
    if scene["kind"] == "challenge":
        if "category" in scene:
            draw.rectangle((x, 105, 1830, 174), fill=INK)
            draw.text(
                (x, 140),
                "VIEWER CHALLENGE  /  " + scene["category"].upper(),
                font=font(22),
                fill=TEAL,
                anchor="lm",
            )
        draw.rectangle((x, 282, 1820, 635), fill=INK)
        for j, part in enumerate(textwrap.wrap(scene["question"], 36)):
            draw.text((x, 306 + j * 54), part, font=font(39), fill=WHITE)
        draw.text(
            (x, 555),
            (
                f"{countdown} second{'s' if countdown != 1 else ''} to think"
                if countdown
                else "Assess the position"
            ),
            font=font(30),
            fill=GOLD,
        )
    if scene.get("lesson_number"):
        draw.rectangle((x, 100, 1820, 176), fill=INK)
        draw.text(
            (x, 140),
            f"LESSON {scene['lesson_number']}   /   POSITION REVIEW",
            font=font(22),
            fill=TEAL,
            anchor="lm",
        )
        draw.rectangle((x, 395, 1820, 454), fill=INK)
        draw.text(
            (x, 420), view["lesson_reference"], font=font(25), fill=TEAL, anchor="lm"
        )
    if overlay and "diagram" in overlay:
        data = overlay["diagram"]
        draw.rectangle((x, 470, 1820, 636), fill=INK)
        draw.text(
            (x, 477),
            data["kind"].replace("_", " ").upper()
            + "   /   "
            + data["meaning"].upper(),
            font=font(21),
            fill=GOLD,
        )
        for j, part in enumerate(
            textwrap.wrap(data["label"], 34 if data["kind"] == "comparison" else 47)
        ):
            draw.text((x, 521 + j * 38), part, font=font(30), fill=WHITE)

    if view["visible"] and "comparison" in scene:
        scores = scene["comparison"]
        draw.rectangle((x, 470, 1820, 636), fill=INK)
        draw.text(
            (x, 477),
            f"CHOICES AT THE FORK   /   WHITE PERSPECTIVE   /   DEPTH {scores['depth']}",
            font=font(20),
            fill=GOLD,
        )
        for j, (label, key) in enumerate(
            (("Game move", "played"), ("Alternative", "alternative"))
        ):
            draw.text((x, 524 + j * 48), label, font=font(29), fill=WHITE)
            draw.text(
                (x + 330, 524 + j * 48),
                score_label(scores[key]),
                font=font(29),
                fill=TEAL,
            )
    if view["visible"]:
        draw.rectangle((x, 733, 1820, 928), fill=INK)
        history_strip(
            draw,
            view["history"],
            view["critical"],
            view["index"],
            view["progress"],
            font,
        )
