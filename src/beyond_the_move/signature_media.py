"""Speech-timed signature shots using the original piece sprites and animation interpolator."""

import math
import textwrap
from functools import lru_cache
import chess
from PIL import Image, ImageDraw
from .broadcast import score_label, ordinate
from .strategy import replay, balance

INK = "#101e29"
WHITE = "#f2edde"
BLUE = "#85c8df"
GOLD = "#efbf78"
MINT = "#90ded2"


@lru_cache(64)
def icon(symbol, cell):
    from .media import sprite

    return sprite(symbol).resize((cell, cell), Image.Resampling.LANCZOS)


def board_panel(im, b, move, t, x, y, size, color, marks=None):
    from .media import center, transition, LEFT, TOP, SIZE

    d = ImageDraw.Draw(im)
    cell = size / 8

    def pos(s):
        return (
            x + (chess.square_file(s) + 0.5) * cell,
            y + (7 - chess.square_rank(s) + 0.5) * cell,
        )

    for s in chess.SQUARES:
        cx, cy = pos(s)
        col = (
            "#dbd8c8"
            if (chess.square_file(s) + chess.square_rank(s)) % 2
            else "#778e96"
        )
        if move and s in (move.from_square, move.to_square):
            col = "#cfb785" if color == GOLD else "#91bcb8"
        d.rectangle(
            (cx - cell / 2, cy - cell / 2, cx + cell / 2, cy + cell / 2), fill=col
        )
    if marks:
        for square in marks["squares"]:
            cx, cy = pos(chess.parse_square(square))
            r = cell * 0.41
            hue = GOLD if marks.get("weights", {}).get(square, 1) < 0 else MINT
            if marks["kind"] in ("control", "king_zone", "files", "pawn_support"):
                strength = min(4, abs(marks["weights"].get(square, 1)))
                d.rounded_rectangle(
                    (cx - r, cy - r, cx + r, cy + r),
                    radius=6,
                    fill=(
                        "#ad8a61"
                        if hue == GOLD
                        else ["#8cb8b0", "#75b2a6", "#579e93", "#428e86"][
                            max(0, strength - 1)
                        ]
                    ),
                )
            else:
                d.rounded_rectangle(
                    (cx - r, cy - r, cx + r, cy + r), radius=5, outline=hue, width=5
                )
    for p, (cx, cy) in transition(b, move, t):
        ux = x + (cx - LEFT) * size / (SIZE * 8)
        uy = y + (cy - TOP) * size / (SIZE * 8)
        tile = icon(p.symbol(), round(cell))
        im.paste(tile, (round(ux - cell / 2), round(uy - cell / 2)), tile)
    if marks:
        for a, z in marks["links"]:
            px, py = pos(chess.parse_square(a))
            qx, qy = pos(chess.parse_square(z))
            ang = math.atan2(qy - py, qx - px)
            qx -= 13 * math.cos(ang)
            qy -= 13 * math.sin(ang)
            d.line((px, py, qx, qy), fill=GOLD, width=5)
            d.polygon(
                [
                    (qx, qy),
                    (qx - 17 * math.cos(ang - 0.5), qy - 17 * math.sin(ang - 0.5)),
                    (qx - 17 * math.cos(ang + 0.5), qy - 17 * math.sin(ang + 0.5)),
                ],
                fill=GOLD,
            )
    from .media import font

    for k in range(8):
        d.text(
            (x + (k + 0.87) * cell, y + size - 2),
            chess.FILE_NAMES[k],
            font=font(max(13, int(cell * 0.17))),
            fill="#243c46",
            anchor="ms",
        )
        d.text(
            (x + 2, y + k * cell + 1),
            str(8 - k),
            font=font(max(13, int(cell * 0.17))),
            fill="#243c46",
        )
    d.rectangle((x - 2, y - 2, x + size + 1, y + size + 1), outline=color, width=3)


def diagram_at_start(board):
    from .strategy import diagram

    return diagram(board, "control")


def frame(game, scene, shot, progress, caption, positions, history, reveal=False):
    from .media import font, fit

    im = Image.new("RGB", (1920, 1080), INK)
    d = ImageDraw.Draw(im)

    def label(x, y, text, size=30, color=WHITE):
        d.text((x, y), text, font=font(size), fill=color)

    ref = shot["position"]
    b = chess.Board(positions[ref])
    kind = scene["kind"]
    accent = GOLD if kind == "parallel" else MINT
    label(78, 25, "Beyond the Move", 31)
    label(960, 30, scene["chapter"].upper(), 23, accent)
    d.line((78, 83, 1840, 83), fill="#45606c", width=2)
    title = scene["signature"]["title"]
    fit(d, (78, 120), title, 39, 1740)
    if kind == "parallel":
        focus = shot.get("focus", "both")
        layout = {
            "both": [(160, 200, 640), (1110, 200, 640)],
            "actual": [(100, 192, 668), (1190, 270, 480)],
            "alternative": [(235, 270, 480), (1010, 192, 668)],
            "restore": [(100, 192, 670)],
        }[focus]
        neutral = [(160, 200, 640), (1110, 200, 640)]
        if focus in ("actual", "alternative"):
            layout = [
                tuple(round(a + (b - a) * progress) for a, b in zip(start, end))
                for start, end in zip(neutral, layout)
            ]
        for k, (x, y, size) in enumerate(layout):
            data = shot["right" if k else "left"]
            state = replay(b, data["path"])
            move = state.parse_uci(data["move"]) if data["move"] else None
            col = GOLD if k else BLUE
            name = "ALTERNATIVE" if k else "ACTUAL GAME"
            label(x, y - 43, name, 27, col)
            board_panel(im, state, move, progress, x, y, size, col)
            end = replay(state, [move.uci()]) if move and progress >= 1 else state
            san = (
                state.san(move)
                if move
                else (
                    "Fork position"
                    if not data["path"]
                    else b.variation_san([chess.Move.from_uci(u) for u in data["path"]])
                )
            )
            fit(
                d,
                (x, y + size + 29),
                san + f"    ·    Material W {balance(end):+d}",
                27,
                750,
            )
            if reveal and shot.get("scores"):
                label(
                    x,
                    y + size + 46,
                    f"Root choice · White {score_label(shot['scores'][k])} · depth {shot['depths'][k]}",
                    22,
                    col,
                )
    else:
        mark = None
        move = None
        t = progress
        current = ref
        if "rewind" in shot:
            route = shot["rewind"]
            v = min(len(route) - 1, progress * (len(route) - 1))
            j = int(v)
            current = route[j]
            if j < len(route) - 1:
                b = chess.Board(positions[route[j + 1]])
                move = b.parse_uci(game["mainline"][int(current[1:]) - 1]["uci"])
                t = 1 - (v - j)
            else:
                b = chess.Board(positions[current])
        elif "left" in shot:
            data = shot["left"]
            b = replay(b, data["path"])
            move = b.parse_uci(data["move"]) if data["move"] else None
        elif "map" in shot:
            mark = shot["map"]
            if mark["moves"]:
                if progress >= 1:
                    b = replay(b, mark["moves"])
                else:
                    offset = progress * len(mark["moves"])
                    j = int(offset)
                    b = replay(b, mark["moves"][:j])
                    move = b.parse_uci(mark["moves"][j])
                    t = offset - j
                    if mark["kind"] == "control":
                        mark = diagram_at_start(b)

        elif "candidate" in shot:
            m = b.parse_uci(shot["candidate"])
            mark = dict(
                kind="candidate",
                squares=[chess.square_name(m.from_square)],
                links=[
                    [chess.square_name(m.from_square), chess.square_name(m.to_square)]
                ],
            )
        elif "highlight" in shot:
            mark = dict(kind="piece", squares=[shot["highlight"]], links=[])
        board_panel(im, b, move, t, 112, 173, 706, accent, mark)
        heading = {
            "discussion": shot["speaker"].title()
            + "  /  "
            + ("The Attacker" if shot["speaker"] == "alex" else "The Strategist"),
            "detective": "Case file",
            "strategic": "Position study",
        }[kind]
        label(935, 185, heading, 40, accent)
        index = int(current[1:])
        ply = game["mainline"][index - 1] if index else None
        where = (
            f"After {ply['fullmove']}{'.' if ply['side']=='white' else '...'} {ply['san']}"
            if ply
            else "Starting position"
        )
        label(935, 285, where, 43)
        detail = (
            "Candidate under review"
            if kind == "discussion"
            else (
                (
                    "Hypothetical defense"
                    if shot.get("hypothetical")
                    else (
                        "Back in the game"
                        if shot.get("restore")
                        else "Rewinding the game" if "rewind" in shot else "Game record"
                    )
                )
                if kind == "detective"
                else mark["meaning"].capitalize()
            )
        )
        label(935, 370, detail, 30)
        if kind == "strategic":
            legend = {
                "control": "Teal · White edge     Amber · Black edge",
                "files": "Teal · open     Amber · semi-open",
                "king_zone": "Shading · number of enemy attackers",
            }.get(mark["kind"], "Highlighted from the verified position")
            label(935, 470, legend, 25, accent)
        if kind == "discussion":
            label(935, 480, b.san(b.parse_uci(shot["candidate"])), 62)
        if kind == "detective" and reveal:
            label(935, 530, "Game evaluation · White perspective", 26)
            cut = history[: index + 1]
            points = [
                (940 + j * 760 / max(1, len(history) - 1), 670 - 60 * ordinate(val))
                for j, val in enumerate(cut)
            ]
            if len(points) > 1:
                d.line(points, fill=MINT, width=5)
            label(935, 735, score_label(cut[-1]), 34)
    d.rectangle((0, 932, 1920, 1080), fill="#0b151d")
    for j, text in enumerate(caption.splitlines()):
        d.text((960, 983 + 43 * j), text, font=font(34), fill=WHITE, anchor="mm")
    return im


def chapter(image, title, progress):
    from .media import font

    overlay = Image.new("RGBA", image.size)
    d = ImageDraw.Draw(overlay)
    alpha = round(210 * (1 - progress))
    d.rectangle((930, 186, 1840, 300), fill=(12, 25, 34, alpha))
    d.text((958, 204), title, font=font(49), fill=(244, 237, 220, alpha))
    return Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB")
