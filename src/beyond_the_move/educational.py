"""Search-derived importance, candidate comparisons and short exhaustive mate proofs."""

from functools import lru_cache

import chess
from .relationships import witnesses, VALUE

DEFAULTS = dict(
    swing_cp=90,
    gap_cp=85,
    answer_cp=30,
    critical=0.58,
    countdown=6,
    max_branch_plies=6,
    evaluation_mode="after_commentary",
    min_spacing=3,
)
MODES = ("always", "hidden", "after_commentary", "after_challenge", "after_variation")


def settings(overrides):
    unknown = set(overrides) - set(DEFAULTS)
    if unknown:
        raise ValueError(f"Unknown educational settings: {sorted(unknown)}")
    cfg = DEFAULTS | overrides
    for key, low, high in (
        ("swing_cp", 1, 2000),
        ("gap_cp", 1, 2000),
        ("answer_cp", 0, 300),
        ("countdown", 0, 30),
        ("max_branch_plies", 2, 10),
        ("min_spacing", 1, 30),
    ):
        if type(cfg[key]) != int or not low <= cfg[key] <= high:
            raise ValueError(f"Invalid {key}")
    if (
        type(cfg["critical"]) not in (int, float)
        or not 0 < cfg["critical"] <= 1
        or cfg["evaluation_mode"] not in MODES
    ):
        raise ValueError("Invalid threshold or evaluation mode")
    return cfg


def utility(score):
    if "cp_white" in score:
        return score["cp_white"]
    if "mate_for" in score:
        return (100000 - min(9999, score["moves"])) * (
            1 if score["mate_for"] == "white" else -1
        )
    return {"white_win": 100000, "black_win": -100000, "draw": 0}[score["terminal"]]


@lru_cache(maxsize=8192)
def proves_mate(fen, attacker, remaining):
    board = chess.Board(fen)
    if board.is_checkmate():
        return board.turn != attacker
    if not remaining or board.is_game_over():
        return False

    def children():
        for move in board.legal_moves:
            board.push(move)
            value = proves_mate(board.fen(), attacker, remaining - 1)
            board.pop()
            yield value

    return any(children()) if board.turn == attacker else all(children())


def assess(board, ply, row, cfg, next_move=None):
    move = board.parse_uci(ply["uci"])
    after = board.copy(stack=False)
    after.push(move)
    features = witnesses(board, move)
    kinds = {f["kind"] for f in features}
    reasons = {}

    def signal(key, value):
        reasons[key] = value

    loss = row["loss_cp"] or 0
    pre, post = row["pre"], row["post"]
    swing = (
        abs(pre["cp_white"] - post["cp_white"])
        if "cp_white" in pre and "cp_white" in post
        else 0
    )
    if max(loss, swing) >= cfg["swing_cp"]:
        signal("evaluation swing", min(0.60, 0.30 + max(loss, swing) / 1500))
    cand = row["candidates"]
    gap = (
        abs(utility(cand[0]["score"]) - utility(cand[1]["score"]))
        if len(cand) > 1
        else 0
    )
    if (
        gap >= cfg["gap_cp"]
        and row["best"] == ply["uci"]
        and (
            board.is_check()
            or any(
                board.is_attacked_by(not board.turn, s)
                for s in board.pieces(chess.QUEEN, board.turn)
            )
            or utility(pre) * (1 if board.turn else -1) < 0
        )
    ):
        signal("defensive resource", 0.48)
    if board.legal_moves.count() == 1:
        signal("forced reply", 0.45)
    best = board.parse_uci(row["best"])
    if (
        row["best"] != ply["uci"]
        and (loss >= cfg["swing_cp"] or row["mate_transition"])
        and (board.is_capture(best) or board.gives_check(best))
    ):
        signal("missed tactical opportunity", 0.46)
    pv = row["played"]["pv"]
    if len(pv) >= 2:
        reply = after.parse_uci(pv[1])
        taken = (
            VALUE[board.piece_type_at(move.to_square) or 0]
            if not board.is_en_passant(move)
            else 1
        )
        if (
            after.is_capture(reply)
            and reply.to_square == move.to_square
            and VALUE[after.piece_type_at(move.to_square)] > taken + 1
        ):
            signal("material offered in engine line", 0.43)
    if next_move:
        reply = after.parse_uci(next_move)
        if (
            after.is_capture(reply)
            and reply.to_square == move.to_square
            and VALUE[after.piece_type_at(move.to_square)]
            > VALUE[board.piece_type_at(move.to_square) or 0] + 1
        ):
            signal(
                (
                    "material offered in engine line"
                    if "material offered in engine line" in reasons
                    else "material given in game"
                ),
                0.43,
            )
    if board.is_attacked_by(not board.turn, move.from_square) and (
        after.is_check() or "fork" in kinds
    ):
        signal("counterattack changes initiative", 0.3)
    if board.is_capture(move) and any(
        board.pawns & file and not after.pawns & file for file in chess.BB_FILES
    ):
        signal("open file created", 0.32)
    if {"pin", "fork", "skewer", "discovery"} & kinds:
        signal("tactical pattern", 0.38)
    if "pawn_structure" in kinds and board.is_capture(move):
        signal("pawn structure change", 0.35)
    if board.is_castling(move) or (board.queens and not after.queens):
        signal("strategic transition", 0.42)
    if board.is_check() != after.is_check():
        signal("forcing tempo", 0.15)
    if (
        after.is_check()
        and len(pv) >= 3
        and loss < cfg["answer_cp"]
        and board.gives_check(move)
    ):
        signal("forcing continuation", 0.15)
    if (
        "mate_for" in row["played"]["score"]
        and row["played"]["score"]["mate_for"] == ply["side"]
    ):
        signal("engine mating combination", 0.55)
    if after.is_checkmate():
        signal("checkmate", 1)
    if not reasons:
        signal("piece placement", 0.12)
    row["importance"] = round(min(1, 0.08 + sum(reasons.values())), 3)
    row["importance_reasons"] = list(reasons)
    return features


def choose_branches(game, rows, cfg, limit):
    choices = []
    for i, (ply, row) in enumerate(zip(game["mainline"], rows)):
        board = chess.Board(game["positions"][i]["fen"])
        for c in row["candidates"]:
            if c["uci"] == ply["uci"] or row["post"].get("terminal"):
                continue
            move = board.parse_uci(c["uci"])
            diff = (utility(row["played"]["score"]) - utility(c["score"])) * (
                1 if board.turn else -1
            )
            if c["uci"] == row["best"] and diff <= -cfg["answer_cp"]:
                label = "Recommended continuation"
            elif diff >= cfg["swing_cp"]:
                label = "Inferior continuation"
            elif board.gives_check(move) or board.is_capture(move):
                label = "Hypothetical continuation"
            else:
                continue
            choices.append(
                (
                    row["importance"]
                    + min(abs(diff), 300) / 1000
                    + (0.42 if label == "Recommended continuation" else 0),
                    i,
                    c["uci"],
                    label,
                )
            )
            break
    picked = []
    for _, i, u, label in sorted(choices, reverse=True):
        if len(picked) >= limit:
            break
        if all(abs(i - old) >= max(2, len(rows) // 6) for old, _, _ in picked):
            picked.append((i, u, label))
    return picked


def challenge_options(game, analysis, cfg, count, categories=None):
    pool = []
    for i, (ply, row) in enumerate(zip(game["mainline"], analysis["rows"])):
        board = chess.Board(game["positions"][i]["fen"])
        if board.legal_moves.count() < 2:
            continue
        played = row["played"]
        side = ply["side"].capitalize()
        best = ply["uci"] == row["best"]
        score = played["score"]
        move = board.parse_uci(ply["uci"])
        board.push(move)
        mate = score.get("moves", 0)
        if (
            best
            and score.get("mate_for") == ply["side"]
            and 1 <= mate <= 2
            and proves_mate(board.fen(), not board.turn, 2 * mate - 2)
        ):
            kind = "mate"
            question = f"{side} to move. Can you force checkmate in {mate}?"
        elif best and "defensive resource" in row["importance_reasons"]:
            kind = "defense"
            question = f"What defensive resource does {side} have here?"
        elif (
            best
            and (
                "tactical pattern" in row["importance_reasons"]
                or "material offered in engine line" in row["importance_reasons"]
            )
            and utility(score) * (1 if ply["side"] == "white" else -1) >= 200
        ):
            kind = "tactic"
            question = f"Which tactic does Stockfish favor for {side} here?"
        elif chess.Board(game["positions"][i]["fen"]).is_check():
            kind = "threat"
            question = (
                f"Identify the checking piece and find a legal answer for {side}."
            )
        elif best and row["importance"] >= cfg["critical"]:
            kind = "best"
            question = f"Which move would you recommend for {side} in this position?"
        else:
            kind = "predict"
            question = (
                f"What would you play for {side}? Try to predict the game continuation."
            )
        answers = [ply["uci"]]
        if kind == "best":
            answers = list(
                dict.fromkeys(
                    [ply["uci"]]
                    + [
                        c["uci"]
                        for c in row["candidates"]
                        if abs(utility(c["score"]) - utility(row["pre"]))
                        <= cfg["answer_cp"]
                    ]
                )
            )
        if kind == "threat":
            before = chess.Board(game["positions"][i]["fen"])
            answers = [m.uci() for m in before.legal_moves]
        line = played["pv"][
            : 2 * mate - 1 if kind == "mate" else min(cfg["max_branch_plies"], 3)
        ]
        if kind == "mate":
            replay = chess.Board(game["positions"][i]["fen"])
            for u in line:
                replay.push_uci(u)
            if not replay.is_checkmate():
                continue
        pool.append(
            dict(
                origin=ply["before"],
                index=i,
                type=kind,
                question=question,
                answers=answers,
                candidates=[c["uci"] for c in row["candidates"]],
                line=line,
                difficulty=(
                    "advanced"
                    if row["importance"] >= 0.8
                    else "intermediate" if row["importance"] >= 0.45 else "beginner"
                ),
                importance=row["importance"],
                countdown=cfg["countdown"],
                explanation="",
                checking_squares=(
                    [
                        chess.square_name(s)
                        for s in chess.Board(game["positions"][i]["fen"]).checkers()
                    ]
                    if kind == "threat"
                    else []
                ),
            )
        )
    if categories is not None:
        from .signature import category

        pool = [q for q in pool if category(q, analysis["rows"]) in categories]
    chosen = []
    while pool and len(chosen) < count:

        def priority(q):
            return (
                q["importance"]
                - (0.4 if q["type"] == "predict" else 0)
                + (0.25 if q["type"] not in {x["type"] for x in chosen} else 0)
                + (0.38 if q["type"] == "mate" else 0)
            )

        q = max(pool, key=priority)
        chosen.append(q)
        pool = [x for x in pool if abs(x["index"] - q["index"]) >= cfg["min_spacing"]]
    return sorted(chosen, key=lambda q: q["index"])
