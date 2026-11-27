import re
import chess
from ..chesswork import spoken_move
from . import prompt


def verify(game, analysis, script, storyboard, education=None, categories=None):
    prompt("review")
    positions = {p["id"]: p["fen"] for p in game["positions"]}
    evidence = {f["id"] for f in analysis["facts"]} | set(game["sources"])
    for p, row in zip(game["mainline"], analysis["rows"], strict=True):
        board = chess.Board(positions[p["before"]])
        move = board.parse_uci(p["uci"])
        if board.san(move) != p["san"] or row["ply"] != p["id"]:
            raise ValueError("Move identity mismatch")
        for item in [row["played"], *row["candidates"]]:
            test = board.copy()
            if item["pv"][0] != item["uci"]:
                raise ValueError("Invalid candidate root")
            for u in item["pv"]:
                test.push_uci(u)
        board.push(move)
        if board.fen() != positions[p["after"]]:
            raise ValueError("Invalid actual endpoint")
    lines = list(analysis["variations"])
    if education:
        from .education import lesson_cards, solution_lines
        from ..educational import challenge_options
        from ..relationships import witnesses

        rows = analysis["rows"]
        expected = challenge_options(
            game,
            analysis,
            education["settings"],
            len(education["challenges"]),
            categories,
        )
        for q, answer in zip(education["challenges"], expected, strict=True):
            if any(
                q[k] != answer[k]
                for k in (
                    "origin",
                    "type",
                    "answers",
                    "line",
                    "question",
                    "checking_squares",
                    "countdown",
                )
            ):
                raise ValueError("Unverified challenge answer or line")
        for line in solution_lines(education):
            board = chess.Board(positions[line["origin"]])
            for u in line["moves"]:
                board.push_uci(u)
            lines.append(dict(line, end_fen=board.fen()))
        if storyboard["history"] != [rows[0]["pre"]] + [r["post"] for r in rows]:
            raise ValueError("Incorrect evaluation history")
        scenes = storyboard["scenes"]
        if [s["entry"] for s in scenes if s["kind"] == "challenge"] != [
            q["origin"] for q in education["challenges"]
        ]:
            raise ValueError("Quiz coverage disagrees with the coach")
        expected_cards = lesson_cards(game, education)
        if [
            (s["lesson_number"], s.get("diagram_position"))
            for s in scenes
            if "lesson_number" in s
        ] != [(i, c["position"]) for i, c in enumerate(expected_cards, 1)]:
            raise ValueError("Missing educational lesson")
        for q in education["challenges"]:
            idx = next(
                j for j, s in enumerate(scenes) if s["id"] == "q" + str(q["index"])
            )
            if scenes[idx]["pause_ms"] != 1000 * q["countdown"]:
                raise ValueError("Incorrect countdown duration")
            reveal = scenes[idx + 1 : idx + 3 + len(q["line"])]
            if [s["events"][0]["move"] for s in reveal[1:-1]] != q["line"] or reveal[
                -1
            ]["exit"] != q["origin"]:
                raise ValueError(
                    "Challenge reveal does not replay and restore the solution"
                )
        for sc in storyboard["scenes"]:
            if sc["kind"] == "challenge" and (
                sc["evaluation"] != "hidden" or len(sc["events"]) != 1
            ):
                raise ValueError("Challenge reveals its solution prematurely")
            if "comparison" in sc:
                origin = sc["exit"]
                row = rows[int(origin[1:])]
                line = next(
                    l
                    for l in analysis["variations"]
                    if l["origin"] == origin and l["id"] == sc["events"][0]["line"]
                )
                candidate = next(
                    c for c in row["candidates"] if c["uci"] == line["moves"][0]
                )
                if sc["comparison"] != {
                    "played": row["played"]["score"],
                    "alternative": candidate["score"],
                    "depth": analysis["engine"]["depth"],
                }:
                    raise ValueError("Invalid variation comparison")
            if sc.get("diagram_position") not in (None, *positions):
                raise ValueError("Unknown lesson position")
            if any(
                e["position"] not in positions
                for e in sc["events"]
                if e["position"].startswith("p")
            ):
                raise ValueError("Unknown event position")
            if sc["kind"] == "challenge" and sc["question"] != next(
                q["question"]
                for q in education["challenges"]
                if q["origin"] == sc["entry"]
            ):
                raise ValueError("Challenge prompt mismatch")
            for event in sc["events"][1:]:
                if event["kind"] == "diagram":
                    state = chess.Board(positions[sc["entry"]])
                    move = state.parse_uci(sc["events"][0]["move"])
                    if (
                        event["position"] != sc["exit"]
                        or event["diagram"] not in witnesses(state, move)
                        or event["squares"] != event["diagram"]["squares"]
                    ):
                        raise ValueError("Diagram lacks a board witness")
    for line in lines:
        state = chess.Board(positions[line["origin"]])
        for i, u in enumerate(line["moves"], 1):
            state.push_uci(u)
            positions[f"{line['id']}.p{i}"] = state.fen()
        if state.fen() != line["end_fen"]:
            raise ValueError("Invalid branch endpoint")
        evidence.add(line["id"])
    verify_beats(game, script, evidence)
    beats = {b["id"]: b for b in script["beats"]}
    covered = []
    current = None
    origins = {l["id"]: l["origin"] for l in lines}
    for scene in storyboard["scenes"]:
        if (
            current is not None
            and scene["kind"] != "intro"
            and scene["entry"] != current
        ):
            raise ValueError("Broken scene continuity")
        for b in scene["beats"]:
            covered.extend(beats[b]["covered_plies"])
        e = scene["events"][0]
        state = chess.Board(positions[scene["entry"]])
        if e["kind"] == "restore":
            if scene["exit"] != origins[e["line"]]:
                raise ValueError("Invalid branch return")
        else:
            if e["move"]:
                state.push_uci(e["move"])
            if state.fen() != positions[scene["exit"]]:
                raise ValueError("Invalid scene endpoint")
        current = scene["exit"]
    if covered != [p["id"] for p in game["mainline"]]:
        raise ValueError("Incomplete chronological move coverage")
    return positions


class ScriptError(ValueError):
    """A script can be repaired locally from its evidence."""


def verify_beats(game, script, evidence):
    positions = {p["id"]: p["fen"] for p in game["positions"]}
    beats = {b["id"]: b for b in script["beats"]}
    for p in game["mainline"]:
        beat = beats[p["id"]]
        before = chess.Board(positions[p["before"]])
        after = chess.Board(positions[p["after"]])
        phrase = spoken_move(before, before.parse_uci(p["uci"])).lower() + "."
        if not beat["spoken"].lower().startswith(phrase):
            raise ScriptError("Move narration disagrees with game record at " + p["id"])
        for match in re.finditer(
            r"the (bishop|knight|rook|queen|king|pawn) must move",
            beat["spoken"].lower(),
        ):
            alternatives = [
                m
                for m in after.legal_moves
                if chess.piece_name(after.piece_type_at(m.from_square)) != match[1]
            ]
            if alternatives:
                raise ScriptError(
                    "Unsupported forced-piece claim at "
                    + p["id"]
                    + "; review this beat"
                )
    for b in beats.values():
        for c in b["claims"]:
            if set(c["evidence"]) - evidence:
                raise ScriptError("Unresolved claim evidence")
