"""Educational selection shared by coach, storyteller and director."""

import chess
from ..educational import challenge_options, choose_branches
from ..relationships import witnesses

GUIDES = {
    "fork": "When a move attacks two pieces, check whether either can answer with tempo.",
    "pin": "Trace the line through the defender to its king before counting that defender.",
    "discovery": "Look behind the piece that just moved. A second attacker can enter without moving.",
    "skewer": "Follow a checking line past the first target to see what will be exposed.",
    "king_safety": "Before replying to check, compare captures, blocks and king moves.",
    "pawn_structure": "After a pawn capture, count the pawns on each file and check who can defend them.",
    "defense": "Count the defenders of the target again after a reinforcing move.",
    "attack": "Follow the line from the attacker to its target, then look for the defender’s reply.",
    "activity": "Trace the squares a piece gains when it leaves its old post.",
    "control": "A central square can matter even when no piece occupies it.",
    "legal_capture": "Replay the capture and check king safety before relying on it.",
    "comparison": "Compare the starting and ending squares before assessing the move.",
    "material": "After exchanges, count the pieces that remain before choosing a plan.",
    "move_arrow": "Verify the whole route of a move before calculating a reply.",
    "piece": "Locate the active piece before considering its targets.",
    "highlight": "Identify the square where the next decision takes place.",
}


def coaching_plan(game, analysis, notes, cfg, count, audience, categories=None):
    moments = []
    used = {}
    for i, (p, r) in enumerate(zip(game["mainline"], analysis["rows"])):
        board = chess.Board(game["positions"][i]["fen"])
        candidates = witnesses(board, board.parse_uci(p["uci"]))
        text = notes[p["id"]]["explanation"].lower()

        def relevance(item):
            rank = 14 - candidates.index(item)
            if (
                board.is_castling(board.parse_uci(p["uci"]))
                and item["kind"] == "comparison"
            ):
                rank += 30
            return (
                rank
                + sum(s in text for s in item["squares"]) * 2
                - min(4, used.get(item["kind"], 0))
            )

        visual = max(candidates, key=relevance)
        used[visual["kind"]] = used.get(visual["kind"], 0) + 1
        moments.append(
            dict(
                ply=p["id"],
                position=p["after"],
                importance=r["importance"],
                reasons=r["importance_reasons"],
                visual=visual,
            )
        )
    challenges = challenge_options(game, analysis, cfg, count, categories)
    for q in challenges:
        p = game["mainline"][q["index"]]
        board = chess.Board(game["positions"][q["index"]]["fen"])
        move = board.parse_uci(p["uci"])
        facts = witnesses(board, move)
        if q["type"] == "mate":
            q["explanation"] = (
                "After this move, every legal defense still leads to checkmate within the stated distance."
            )
        elif q["type"] == "defense":
            q["explanation"] = (
                "This is the highest-rated defense among the moves Stockfish searched. Follow the opponent’s reply."
            )
        else:
            q["explanation"] = next(
                (
                    fact["label"]
                    for fact in facts
                    if fact["kind"]
                    in (
                        "pin",
                        "fork",
                        "skewer",
                        "discovery",
                        "defense",
                        "legal_capture",
                        "attack",
                        "control",
                    )
                    and fact["label"] != moments[q["index"]]["visual"]["label"]
                ),
                notes[p["id"]]["explanation"],
            )
        if q["checking_squares"]:
            q["explanation"] = (
                "The check comes from "
                + " and ".join(q["checking_squares"])
                + ". "
                + q["explanation"]
            )
    labels = {
        f"v{i}": label
        for i, _, label in choose_branches(
            game, analysis["rows"], cfg, len(analysis["variations"])
        )
    }
    return dict(
        schema_version="0.2",
        kind="education",
        game_id=game["game_id"],
        settings=cfg,
        audience=audience,
        moments=moments,
        challenges=challenges,
        branch_labels=labels,
    )


def chapter_breaks(plan):
    moments = plan["moments"]
    size = len(moments)

    def strongest(start, stop):
        return max(
            range(start, stop), key=lambda i: moments[i]["importance"], default=start
        )

    pivot = strongest(max(1, size // 4), max(2, (size + 1) // 2)) if size > 2 else 1
    finish = (
        strongest(max(pivot + 1, 2 * size // 3), max(pivot + 2, size - 1))
        if size > 4
        else size
    )
    return pivot, finish


def lesson_cards(game, plan):
    cards = []
    kinds = set()
    by_id = {p["id"]: p for p in game["mainline"]}
    for m in sorted(plan["moments"], key=lambda x: -x["importance"]):
        p = by_id[m["ply"]]
        if (
            {"material given in game", "material offered in engine line"}
            & set(m["reasons"])
        ) and "material for initiative" not in kinds:
            src, dst = p["uci"][:2], p["uci"][2:4]
            piece = chess.piece_name(
                chess.Board(
                    game["positions"][int(p["before"][1:])]["fen"]
                ).piece_type_at(chess.parse_square(src))
            )
            cards.append(
                dict(
                    position=m["position"],
                    ply=m["ply"],
                    concept="material for initiative",
                    example=f"The {piece} on {dst} can be taken here.",
                    guidance="Before offering material, calculate the reply to its capture. Look for an open line or a forcing check.",
                )
            )
            kinds.add("material for initiative")
            break
    for m in plan["moments"]:
        if "strategic transition" in m["reasons"] and by_id[m["ply"]]["san"].startswith(
            "O-O"
        ):
            cards.append(
                dict(
                    position=m["position"],
                    ply=m["ply"],
                    concept="rook activation",
                    example=m["visual"]["label"],
                    guidance="When you castle, ask which target the rook can reach from its new file.",
                )
            )
            kinds.add("comparison")
            break
    for m in sorted(plan["moments"], key=lambda x: -x["importance"]):
        v = m["visual"]
        k = v["kind"]
        if k in kinds:
            continue
        kinds.add(k)
        cards.append(
            dict(
                position=m["position"],
                ply=m["ply"],
                concept=k,
                example=v["label"],
                guidance=GUIDES[k],
            )
        )
        if len(cards) == 3:
            break
    # Even a very short score offers different views of a single verified move.
    m = plan["moments"][0]
    p = game["mainline"][0]
    board = chess.Board(game["start_fen"])
    for v in witnesses(board, board.parse_uci(p["uci"])):
        if len(cards) >= 3:
            break
        k = v["kind"]
        if k not in kinds:
            cards.append(
                dict(
                    position=m["position"],
                    ply=m["ply"],
                    concept=k,
                    example=v["label"],
                    guidance=GUIDES[k],
                )
            )
            kinds.add(k)
    if plan["audience"] in ("advanced", "expert"):
        for c in cards:
            c[
                "guidance"
            ] += " Compare the principal variation with the played continuation at this decision."
    return cards


def solution_lines(plan):
    return [
        dict(id="v" + str(q["index"]) + "q", origin=q["origin"], moves=q["line"])
        for q in plan["challenges"]
    ]
