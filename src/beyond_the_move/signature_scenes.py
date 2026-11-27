"""Compile evidence into positioned, speech-anchored shots without advancing the main game cursor."""

from collections import defaultdict
import chess
from .agents.investigators import move_words
from .strategy import replay
from .storage import VALIDATE


def lane(path=(), move=None):
    return dict(path=list(path), move=move)


def blocks(game, plan):
    result = []

    def block(kind, key, ref, title, where):
        block = dict(kind=kind, id=key, origin=ref, title=title, where=where, turns=[])
        result.append(block)
        return block

    def turn(block, text, shot, speaker="narrator"):
        block["turns"].append(dict(text=text, shot=shot, speaker=speaker))

    def shot(ref, **attrs):
        return dict(position=ref, **attrs)

    for c in plan["parallel"]:
        ref = c["origin"]
        b = chess.Board(game["positions"][int(ref[1:])]["fen"])
        seq = block(
            "parallel", "parallel-" + c["id"], ref, "Parallel Universes", "before"
        )
        actual = c["actual"]
        alt = c["alternative"]
        start = shot(ref, left=lane(), right=lane(), focus="both")
        turn(
            seq,
            "Two ways forward from the same position. Watch the game on the left and the alternative on the right.",
            start,
        )
        pairs = (
            [
                (i if i < len(actual) else None, i if i < len(alt) else None)
                for i in range(max(len(actual), len(alt)))
            ]
            if c["mode"] == "synchronized"
            else [(i, None) for i in range(len(actual))]
            + [(None, j) for j in range(len(alt))]
        )
        left = []
        right = []
        for i, j in pairs:
            u = actual[i] if i is not None else None
            v = alt[j] if j is not None else None
            bits = []
            if u:
                bits.append("In the game, " + move_words(replay(b, left), u) + ".")
            if v:
                bits.append(
                    "On the other board, " + move_words(replay(b, right), v) + "."
                )
            turn(
                seq,
                " ".join(bits),
                shot(ref, left=lane(left, u), right=lane(right, v), focus="both"),
            )
            if u:
                left.append(u)
            if v:
                right.append(v)
        from .strategy import balance

        difference = balance(replay(b, left)) - balance(replay(b, right))
        material_note = (
            " White keeps more material on the game board."
            if difference > 0
            else (
                " White has more material in the alternative."
                if difference < 0
                else " The material balance is the same on both boards."
            )
        )
        turn(
            seq,
            c["lesson"] + material_note,
            shot(
                ref,
                left=lane(left),
                right=lane(right),
                focus=plan["settings"].get("focus", "alternative"),
                scores=[c["actual_score"], c["alternative_score"]],
                depths=[c["actual_depth"], c["alternative_depth"]],
            ),
        )
        turn(
            seq,
            "Back to the decision in the game.",
            shot(ref, left=lane(), right=lane(), focus="restore"),
        )
    for c in plan["discussions"]:
        ref = c["origin"]
        seq = block(
            "discussion", "studio-" + ref, ref, "In the analysis room", "before"
        )
        for t, f in zip(c["dialogue"], c["findings"], strict=True):
            turn(
                seq,
                t["text"],
                shot(ref, candidate=f["candidate"], role=t["speaker"]),
                t["speaker"],
            )
    for c in plan["investigations"]:
        ref = c["target"]
        i = int(ref[1:])
        b = chess.Board(game["positions"][i - 1]["fen"])
        seq = block("detective", "case-" + ref, ref, "Chess Detective", "after")
        clue = c["contributors"][0] if c["contributors"] else None
        earlier = clue["position"] if clue else c["origin"]
        route = [f"p{k}" for k in range(i, int(earlier[1:]) - 1, -1)]
        turn(
            seq,
            "Rewind to the decision before "
            + move_words(b, c["actual"][0])
            + ". What changed the evaluation?",
            shot(ref, rewind=route),
        )
        if clue:
            turn(seq, clue["observation"], shot(earlier, highlight=clue["square"]))
        turn(
            seq,
            "At the decision, " + move_words(b, c["actual"][0]) + ". " + c["immediate"],
            shot(c["origin"], left=lane([], c["actual"][0])),
        )
        path = []
        for j, u in enumerate(c["alternative"]):
            words = (
                ("Try a different decision: " if j == 0 else "")
                + move_words(replay(b, path), u)
                + "."
            )
            turn(seq, words, shot(c["origin"], left=lane(path, u), hypothetical=True))
            path.append(u)
        turn(
            seq,
            c["lesson"] + " Back to the game.",
            shot(ref, restore=True),
        )
    for item in plan["maps"]:
        ref = item["origin"]
        d = item["diagram"]
        end = f"p{int(ref[1:]) + len(d['moves'])}"
        seq = block(
            "strategic",
            "map-" + ref,
            end,
            d["title"],
            "after" if d["moves"] else "before",
        )
        b = chess.Board(game["positions"][int(ref[1:])]["fen"])
        if d["kind"] == "route":
            line = d["moves"]
            explanation = f"Follow the piece from {line[0][:2]} to {line[0][2:4]}. After the reply it continues to {line[-1][2:4]}."
        elif d["links"]:
            a, z = d["links"][0]
            explanation = f"Trace the line from {a} to {z}. " + (
                "Both pieces influence the same target."
                if d["kind"] == "coordination"
                else (
                    "The highlighted line shows the defensive connection."
                    if d["kind"] == "defenders"
                    else "Follow the verified continuation on the board."
                )
            )
        elif d["kind"] == "mobility":
            explanation = f"{d['title']}. There are {len(d['squares'])} different destinations here."
        elif d["kind"] == "pawn_change":
            explanation = f"Watch the pawn structure after {move_words(b,d['moves'][0])}. The highlighted squares show what changed."
        elif d["kind"] == "control":
            explanation = "Compare the attackers on each central square. Their reach alone cannot tell us whether a capture works."
        elif d["kind"] == "king_zone":
            explanation = f"The opponent attacks {', '.join(d['squares'][:3])} near the king. Check the available replies before judging the danger."
        else:
            explanation = d["title"] + "."
        turn(seq, explanation, shot(ref, map=d))
    return result


def enrich_script(script, game, plan, education):
    index = {b["id"]: b for b in script["beats"]}

    def replace(key, text):
        index[key].update(spoken=text, display=text)
        for claim in index[key]["claims"]:
            claim["text"] = text

    n = plan["narrative"]
    replace("hook", n["hook"])
    white, black = [game["tags"].get(k, "?") for k in ("White", "Black")]
    replace(
        "intro",
        (
            f"{white} has White. {black} has Black. Watch how the balance changes at the critical decisions."
            if "?" not in (white, black)
            else n["theme"] + ". Follow the decisions on each board."
        ),
    )
    for ex in plan["explorations"]:
        name = "v" + ex["origin"][1:] + "-in"
        if name in index:
            board = chess.Board(game["positions"][int(ex["origin"][1:])]["fen"])
            replace(
                name,
                "What changes if we try "
                + move_words(board, ex["line"][0])
                + "? "
                + ex["point"],
            )
    quizzes = education["challenges"]
    recap = (
        f" Think back to the {len(quizzes)} challenge{'s' if len(quizzes)!=1 else ''}. Which reply surprised you?"
        if quizzes
        else ""
    )
    replace("close", n["resolution"] + recap)
    for s in blocks(game, plan):
        for j, t in enumerate(s["turns"]):
            script["beats"].append(
                dict(
                    id=f"{s['id']}-{j}",
                    speaker=t["speaker"],
                    display=t["text"],
                    spoken=t["text"],
                    covered_plies=[],
                    claims=[],
                )
            )
    # Credit supplied analysis as editorial context, never as a player's intention.
    for ref, note in plan["annotations"].items():
        if note["lines"] and ref != "p" + str(len(game["mainline"])):
            i = int(ref[1:])
            key = f"m{i+1}"
            b = chess.Board(game["positions"][i]["fen"])
            alternative = note["lines"][0][0]
            if alternative != game["mainline"][i]["uci"] and (
                i in [int(p[1:]) for p in n["turning_points"]]
            ):
                replace(
                    key,
                    index[key]["spoken"]
                    + " The supplied notes also examine "
                    + move_words(b, alternative)
                    + ".",
                )
    import re

    credits = 0
    for position, note in plan["annotations"].items():
        i = int(position[1:])
        if not i or credits >= 2:
            continue
        comment = re.sub(r"\[%[^\]]*\]", "", note["comment"]).strip()
        if not (15 <= len(comment) <= 150) or any(
            c in comment for c in ('"', "{", "}")
        ):
            continue
        if not any(
            word in comment.lower()
            for word in (
                "pawn",
                "rook",
                "bishop",
                "knight",
                "center",
                "queen",
                "exchange",
                "file",
                "king",
            )
        ):
            continue
        key = f"m{i}"
        entry = index[key]
        attribution = note["annotator"]
        prefix = entry["spoken"].rstrip() + " "
        replace(
            key,
            prefix
            + f"The game notes by {attribution} describe it this way. "
            + comment.rstrip(".")
            + ".",
        )
        credits += 1
    return script


def direct(board, game, plan, education):
    groups = defaultdict(list)
    split = {x["id"] for x in plan["parallel"]}
    for b in blocks(game, plan):
        beats = [f"{b['id']}-{i}" for i in range(len(b["turns"]))]
        ref = b["origin"]
        events = [
            dict(
                id=k + "-cue",
                kind="hold",
                anchor=k + ".start",
                lane="game",
                position=ref,
                move=None,
                line=None,
                squares=[],
                label=b["title"],
            )
            for k in beats
        ]
        shots = [
            dict(t["shot"], anchor=e["id"], speaker=t["speaker"])
            for t, e in zip(b["turns"], events)
        ]
        mode = education["settings"]["evaluation_mode"]
        scene = dict(
            id=b["id"],
            kind=b["kind"],
            entry=ref,
            exit=ref,
            beats=beats,
            events=events,
            pause_ms=320,
            transition="dissolve" if plan["settings"]["cinematic"] else "cut",
            evaluation=(
                "shown"
                if mode == "always"
                or (
                    b["kind"] in ("parallel", "detective") and mode == "after_variation"
                )
                else "hidden"
            ),
            signature=dict(
                title=b["title"], shots=shots, sound=plan["settings"]["sound"]
            ),
        )
        groups[(b["where"], ref)].append(scene)
    scenes = []
    previous = None
    for sc in board["scenes"]:
        if sc["events"][0]["line"] in split:
            continue
        if sc["kind"] == "challenge":
            sc["category"] = plan["challenge_categories"][sc["entry"]]
        if sc["kind"] == "mainline":
            for extra in groups[("before", sc["entry"])]:
                scenes.append(dict(extra, chapter=sc["chapter"]))
        if plan["settings"]["cinematic"] and sc["chapter"] != previous:
            sc["chapter_card"] = sc["chapter"]
            previous = sc["chapter"]
        scenes.append(sc)
        if sc["kind"] == "mainline":
            for extra in groups[("after", sc["exit"])]:
                scenes.append(dict(extra, chapter=sc["chapter"]))
    board.update(scenes=scenes, schema_version="0.3")
    VALIDATE(board)
    return board
