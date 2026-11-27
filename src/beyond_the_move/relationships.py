"""Board witnesses for teaching diagrams. Geometric attacks do not imply a safe capture."""

import chess

VALUE = (0, 1, 3, 3, 5, 9, 100)
sq = chess.square_name


def witnesses(before, move):
    after = before.copy(stack=False)
    after.push(move)
    us = before.turn
    src, dst = move.from_square, move.to_square
    attacker = chess.piece_name(after.piece_type_at(dst))
    result = []

    def add(kind, squares, meaning, label):
        result.append(
            dict(
                kind=kind,
                squares=[sq(s) for s in squares],
                meaning=meaning,
                label=label,
            )
        )

    # Newly exposed attacks by a stationary slider when the moving piece clears its ray.
    for s in chess.scan_forward(after.occupied_co[us] & before.occupied_co[us]):
        if s == dst or after.piece_type_at(s) not in (
            chess.ROOK,
            chess.BISHOP,
            chess.QUEEN,
        ):
            continue
        for t in (after.attacks(s) - before.attacks(s)) & chess.SquareSet(
            after.occupied_co[not us]
        ):
            if src in chess.SquareSet(chess.between(s, t)):
                add(
                    "discovery",
                    [s, t],
                    "geometric",
                    f"Clearing {sq(src)} uncovers the attack from {sq(s)} to {sq(t)}.",
                )
    targets = after.attacks(dst) & chess.SquareSet(after.occupied_co[not us])
    for t in targets:
        if (
            after.is_pinned(not us, t)
            and dst in after.pin(not us, t)
            and after.piece_type_at(dst) in (chess.BISHOP, chess.ROOK, chess.QUEEN)
        ):
            add(
                "pin",
                [dst, t, after.king(not us)],
                "geometric",
                f"The {attacker} pins the piece on {sq(t)} to the king.",
            )
        if after.piece_type_at(dst) in (chess.BISHOP, chess.ROOK, chess.QUEEN):
            for far in chess.scan_forward(after.occupied_co[not us]):
                between = chess.between(dst, far)
                if (
                    between & after.occupied == chess.BB_SQUARES[t]
                    and VALUE[after.piece_type_at(t)] > VALUE[after.piece_type_at(far)]
                ):
                    add(
                        "skewer",
                        [dst, t, far],
                        "geometric",
                        f"Behind the more valuable piece on {sq(t)} sits another target on {sq(far)}.",
                    )
    heavy = sorted(
        (t for t in targets if after.piece_type_at(t) != chess.PAWN),
        key=lambda t: -VALUE[after.piece_type_at(t)],
    )
    if len(heavy) >= 2:
        a, b = heavy[:2]
        add(
            "fork",
            [dst, a, b],
            "geometric",
            f"The {attacker} attacks both {sq(a)} and {sq(b)}.",
        )
    if after.is_check():
        add(
            "king_safety",
            [after.king(not us), *after.checkers()],
            "geometric",
            f"The king on {sq(after.king(not us))} is in check.",
        )
    for t in sorted(targets, key=lambda t: -VALUE[after.piece_type_at(t)])[:1]:
        add(
            "attack",
            [dst, t],
            "geometric",
            f"From {sq(dst)} the {attacker} attacks {sq(t)}.",
        )
    for t in (after.attacks(dst) - before.attacks(src)) & chess.SquareSet(
        after.occupied_co[us]
    ):
        if after.is_attacked_by(not us, t):
            add(
                "defense",
                [dst, t],
                "geometric",
                f"The piece on {sq(t)} gains a defender on {sq(dst)}.",
            )
            break
    if after.piece_type_at(dst) == chess.PAWN:
        pawns = after.pieces(chess.PAWN, us) & chess.SquareSet(
            chess.BB_FILES[chess.square_file(dst)]
        )
        if len(pawns) > 1:
            add(
                "pawn_structure",
                list(pawns),
                "placement",
                f"The pawns on the {sq(dst)[0]} file are doubled.",
            )
    center = [
        s for s in (chess.E4, chess.E5, chess.D4, chess.D5) if s in after.attacks(dst)
    ]
    if center:
        add(
            "control",
            [dst, *center],
            "geometric",
            f"From {sq(dst)} the {attacker} controls {' and '.join(map(sq,center))}.",
        )
    if after.piece_type_at(dst) in (
        chess.BISHOP,
        chess.ROOK,
        chess.KNIGHT,
        chess.QUEEN,
    ):
        gained = list(after.attacks(dst) - before.attacks(src) - {src})
        if gained:
            t = max(gained, key=lambda s: chess.square_distance(dst, s))
            add(
                "activity",
                [dst, t],
                "geometric",
                f"Moving to {sq(dst)} brings {sq(t)} within the {attacker}’s reach.",
            )
    for reply in after.generate_legal_captures():
        if reply.to_square == dst:
            add(
                "legal_capture",
                [reply.from_square, dst],
                "legal",
                f"{sq(reply.from_square)} can legally capture on {sq(dst)}.",
            )
            break
    if before.is_castling(move):
        rook = chess.square(
            5 if before.is_kingside_castling(move) else 3, chess.square_rank(src)
        )
        comparison = f"Compare the two positions: the king reaches {sq(dst)} and the rook comes into play on {sq(rook)}."
    else:
        comparison = f"Compare {sq(src)} before the move with the {attacker} on {sq(dst)} afterward."
    add("comparison", [src, dst], "transition", comparison)
    add(
        "move_arrow",
        [src, dst],
        "transition",
        f"The move connects {sq(src)} and {sq(dst)}.",
    )
    add("piece", [dst], "placement", f"The {attacker} occupies {sq(dst)}.")
    add("highlight", [dst], "placement", f"Focus on {sq(dst)}.")
    add("material", [dst], "placement", "Count the remaining material after the move.")
    return result
