from collections import Counter
from types import SimpleNamespace
import re

import chess

from ..chesswork import opera, spoken_move
from ..storage import ROOT, read
from . import prompt


def piece_at(board, square):
    return f"{chess.piece_name(board.piece_type_at(square))} on {chess.square_name(square)}"


def passed(board, square, color):
    file, rank = chess.square_file(square), chess.square_rank(square)
    return not any(
        abs(file - chess.square_file(p)) <= 1
        and (chess.square_rank(p) - rank) * (1 if color else -1) > 0
        for p in board.pieces(chess.PAWN, not color)
    )


def sentences(text):
    return re.findall(r"[^.!?]+[.!?]?", text.lower())


def describe(board, move, previous, row, earlier_positions, history, frequency):
    after = board.copy(stack=False)
    after.push(move)
    color = board.turn
    side = "White" if color else "Black"
    other = "Black" if color else "White"
    src, dst = move.from_square, move.to_square
    origin, dest = chess.square_name(src), chess.square_name(dst)
    piece = board.piece_type_at(src)
    name = chess.piece_name(piece)
    new_reach = after.attacks(dst) - board.attacks(src)
    options = []

    def offer(weight, idea, text):
        recent = history[-6:].count(idea)
        repeated = sum(frequency[s.strip()] for s in sentences(text))
        score = weight - 12 * recent - min(25, 1.5 * frequency[idea]) - 100 * repeated
        options.append((score, idea, text))

    if previous and previous.to_square != dst:
        attacker = previous.to_square
        if (
            src in board.attacks(attacker)
            and dst not in after.attacks(attacker)
            and piece != chess.KING
        ):
            offer(
                86,
                "escape",
                f"The {piece_at(board,attacker)} attacked {origin}. On {dest} the {name} is out of its reach.",
            )
        if (
            previous.from_square == chess.square_mirror(src)
            and previous.to_square == chess.square_mirror(dst)
            and board.piece_type_at(attacker) == piece
            and board.fullmove_number <= 4
        ):
            offer(
                91,
                "mirror",
                f"{side} mirrors the {name} on {chess.square_name(attacker)}. The two sides now have matching {name} placements on these files.",
            )
    if after.is_checkmate():
        return (
            "mate",
            f"The king on {chess.square_name(after.king(not color))} has no legal answer to the check.",
        )
    if after.is_stalemate():
        return (
            "stalemate",
            f"{other} has no legal move, although the king is outside check. That makes this stalemate.",
        )
    if move.promotion:
        offer(
            100,
            "promotion",
            f"The pawn has reached the last rank and becomes a {chess.piece_name(move.promotion)}.",
        )
    if board.is_en_passant(move):
        victim = chess.square(chess.square_file(dst), chess.square_rank(src))
        offer(
            100,
            "en passant",
            f"The pawn on {chess.square_name(victim)} disappears even though the capturing pawn lands on {dest}. This is en passant.",
        )
    if board.is_castling(move):
        rook = chess.square(
            5 if board.is_kingside_castling(move) else 3, chess.square_rank(src)
        )
        offer(
            95,
            "castling",
            f"The king settles on {dest} and the corner rook enters play on {chess.square_name(rook)}, all in one turn.",
        )

    if after.is_check():
        replies = list(after.legal_moves)
        checkers = ", ".join(piece_at(after, s) for s in after.checkers())
        if len(replies) == 1:
            offer(
                95,
                "forced reply",
                f"{other} has just one legal reply: {spoken_move(after,replies[0])}.",
            )
        elif all(after.piece_type_at(r.from_square) == chess.KING for r in replies):
            escapes = ", ".join(chess.square_name(r.to_square) for r in replies)
            offer(
                84,
                "king escapes",
                f"The check leaves the king a choice of {escapes}. No other piece can intervene.",
            )
        else:
            offer(
                73,
                "check",
                f"The {checkers} gives check. {other} has {len(replies)} legal replies.",
            )
    if board.is_check() and piece != chess.KING and not board.is_capture(move):
        offer(
            92,
            "interpose",
            f"The {name} cuts the checking line at {dest}, letting the king stay on {chess.square_name(board.king(color))}.",
        )

    position_key = tuple(after.fen().split()[:4])
    prior = earlier_positions.get(position_key)
    if prior is not None:
        offer(
            94,
            "repetition",
            f"This brings back the position from {prior}, with {other} to move again.",
        )

    if board.is_capture(move) and not board.is_en_passant(move):
        taken = board.piece_type_at(dst)
        if taken == chess.QUEEN and not after.queens:
            offer(
                94,
                "queen trade",
                f"The last queen leaves the board on {dest}. The remaining pieces will have to carry the attack.",
            )
        if previous and previous.to_square == dst and previous.was_capture:
            offer(
                71,
                "recapture",
                f"The {chess.piece_name(taken)} that just captured on {dest} is gone in turn. {side} has a {name} there now.",
            )
        if taken != chess.PAWN and not after.pieces(taken, not color):
            offer(
                65,
                "last piece",
                f"With the capture on {dest}, {other} loses the last {chess.piece_name(taken)}.",
            )

    for target in chess.scan_forward(after.occupied_co[not color]):
        if after.is_pinned(not color, target) and not board.is_pinned(
            not color, target
        ):
            offer(
                82,
                "pin",
                f"The {piece_at(after,target)} is now pinned to its king on {chess.square_name(after.king(not color))}.",
            )
    for sq in chess.scan_forward(after.occupied_co[color] & board.occupied_co[color]):
        slider = after.piece_type_at(sq)
        if slider not in (chess.BISHOP, chess.ROOK, chess.QUEEN) or sq == dst:
            continue
        opened = after.attacks(sq) - board.attacks(sq)
        if len(opened) >= 2 and src in board.attacks(sq):
            farthest = max(opened, key=lambda s: chess.square_distance(sq, s))
            offer(
                64,
                "opened line",
                f"Leaving {origin} clears a line for the {piece_at(after,sq)}. Its reach now extends to {chess.square_name(farthest)}.",
            )

    targets = sorted(
        (
            s
            for s in new_reach
            if after.color_at(s) == (not color) and after.piece_type_at(s) != chess.KING
        ),
        key=lambda s: -after.piece_type_at(s),
    )
    if len(targets) >= 2:
        offer(
            77,
            "double attack",
            f"From {dest} the {name} puts pressure on two targets, the {piece_at(after,targets[0])} and the {piece_at(after,targets[1])}.",
        )
    for s in targets:
        if not after.attackers(not color, s) and not after.is_pinned(color, dst):
            offer(
                71,
                "loose target",
                f"Who is guarding {chess.square_name(s)}? The {name} attacks the {piece_at(after,s)}, and none of {other}’s pieces protect it.",
            )
        offer(
            62 + after.piece_type_at(s),
            "attack",
            f"The {piece_at(after,s)} comes under attack from {dest}.",
        )
    for s in new_reach:
        if after.color_at(s) == color and after.piece_type_at(s) != chess.KING:
            press = after.attackers(not color, s)
            if press:
                attacker = max(press, key=lambda a: after.piece_type_at(a))
                offer(
                    72,
                    "contested square",
                    f"The {piece_at(after,attacker)} is aiming at {chess.square_name(s)}. The {name} adds protection to the {piece_at(after,s)}.",
                )
            offer(
                51 + bool(after.attackers(not color, s)) * 12,
                "support",
                f"The {piece_at(after,s)} gains a defender on {dest}.",
            )

    if piece == chess.PAWN:
        steps = abs((7 if color else 0) - chess.square_rank(dst))
        if not move.promotion and passed(after, dst, color):
            offer(
                79,
                "passed pawn",
                f"The {dest[0]} pawn is a passer. It has {steps} {'rank' if steps==1 else 'ranks'} left to cover before reaching {dest[0]}{8 if color else 1}.",
            )
        file = chess.square_file(dst)
        doubled = [
            p
            for p in after.pieces(chess.PAWN, color)
            if p != dst and chess.square_file(p) == file
        ]
        if doubled and chess.square_file(src) != file:
            offer(
                81,
                "doubled pawns",
                (
                    f"The recapture leaves two pawns on the {dest[0]} file, one on {dest} and one on {chess.square_name(doubled[0])}."
                    if previous and previous.was_capture and previous.to_square == dst
                    else f"The capture puts two friendly pawns on the {dest[0]} file, at {dest} and {chess.square_name(doubled[0])}."
                ),
            )
    if piece == chess.KING:
        for pawn in chess.scan_forward(after.pawns):
            pawn_color = after.color_at(pawn)
            forward = pawn + (8 if pawn_color else -8)
            if passed(after, pawn, pawn_color) and dst == forward:
                offer(
                    87,
                    "blockade",
                    f"The king stands directly in front of the pawn on {chess.square_name(pawn)}. Its path to promotion is blocked at {dest}.",
                )
            if pawn_color == color and pawn in new_reach and passed(after, pawn, color):
                offer(
                    80,
                    "escort",
                    f"The passed pawn on {chess.square_name(pawn)} now has its king beside it on {dest}.",
                )
        for pawn in after.pieces(chess.PAWN, not color):
            distance = chess.square_distance(dst, pawn)
            if distance < chess.square_distance(src, pawn) and distance <= 3:
                offer(
                    65 + (4 - distance),
                    "king approach",
                    (
                        f"The king is now adjacent to the enemy pawn on {chess.square_name(pawn)}."
                        if distance == 1
                        else f"From {dest}, the king is {distance} steps from the pawn on {chess.square_name(pawn)}, one step closer than before."
                    ),
                )
    if piece == chess.ROOK and not any(
        chess.square_file(p) == chess.square_file(dst)
        for p in chess.scan_forward(after.pawns)
    ):
        offer(
            70,
            "open file",
            f"There are no pawns on the {dest[0]} file. The rook can use it to work its way into the position.",
        )
    if src in board.attacks(board.king(color)) and piece == chess.PAWN and dst != src:
        king = board.king(color)
        if src in chess.SquareSet(
            chess.BB_KING_ATTACKS[king]
        ) and not after.is_attacked_by(not color, src):
            offer(
                49,
                "flight square",
                f"The pawn vacates {origin} beside its own king. That square is empty and outside enemy control.",
            )

    if (
        piece in (chess.KNIGHT, chess.BISHOP)
        and chess.square_rank(src) == (0 if color else 7)
        and chess.square_rank(dst) != (0 if color else 7)
    ):
        offer(
            58,
            "development",
            f"{side} brings the {name} off the back rank. From {dest} it reaches {len(after.attacks(dst))} squares.",
        )
    central = [
        chess.square_name(s)
        for s in new_reach
        if s in (chess.E4, chess.E5, chess.D4, chess.D5)
    ]
    if central:
        offer(
            50,
            "center",
            f"{' and '.join(central)} {'comes' if len(central)==1 else 'come'} within reach of the {name} on {dest}.",
        )
    fresh_squares = new_reach - {src}
    if fresh_squares:
        sq = max(fresh_squares, key=lambda s: (chess.square_distance(dst, s), s))
        offer(
            37,
            "reach",
            f"The move from {origin} puts {chess.square_name(sq)} within the {name}’s reach.",
        )
    alternatives = [v for v in row["candidates"] if v["uci"] != move.uci()]
    if alternatives:
        candidate = chess.Move.from_uci(alternatives[0]["uci"])
        offer(
            40,
            "candidate",
            f"Stockfish also considered {spoken_move(board,candidate)} from this position.",
        )
    if not options:
        offer(
            1,
            "continuation",
            f"From {dest} the {name} covers {', '.join(chess.square_name(s) for s in after.attacks(dst)) or 'no further squares'}.",
        )
    _, idea, text = max(options, key=lambda item: item[0])
    return idea, text


def prepare(game, analysis, *, use_archive=True):

    curated = read(ROOT / "assets/opera.json") if use_archive and opera(game) else []
    notes = {}
    history = []
    frequency = Counter()
    board = chess.Board(game["start_fen"])
    positions = {tuple(board.fen().split()[:4]): "the start of the game"}
    previous = None
    for i, (ply, row) in enumerate(
        zip(game["mainline"], analysis["rows"], strict=True)
    ):
        move = board.parse_uci(ply["uci"])
        if curated:
            text = curated[i]
        else:
            idea, text = describe(
                board, move, previous, row, positions, history, frequency
            )
            history.append(idea)
            frequency.update([idea, *(s.strip() for s in sentences(text))])
        notes[ply["id"]] = dict(
            explanation=text, evidence=row["facts"], importance=row["importance"]
        )
        if not curated:
            notes[ply["id"]]["idea"] = idea
        previous = SimpleNamespace(
            to_square=move.to_square,
            from_square=move.from_square,
            was_capture=board.is_capture(move),
        )
        side = "White" if board.turn else "Black"
        label = f"{side}’s move {board.fullmove_number}"
        board.push(move)
        positions[tuple(board.fen().split()[:4])] = label
    return dict(
        instructions=prompt("coach"), notes=notes, variations=analysis["variations"]
    )
