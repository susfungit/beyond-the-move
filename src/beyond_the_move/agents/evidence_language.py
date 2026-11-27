"""Describe replayed positions in spoken chess language."""

import chess
from ..chesswork import spoken_move
from ..strategy import replay


def move_words(board, u):
    m = board.parse_uci(u)
    words = spoken_move(board, m)
    if board.is_capture(m) and board.piece_type_at(m.from_square) == chess.PAWN:
        words = (
            f"the pawn from {chess.square_name(m.from_square)} takes on {chess.square_name(m.to_square)}"
            + (", check" if board.gives_check(m) else "")
        )
    return words


def consequence(board, moves):
    first = board.parse_uci(moves[0])
    dst = chess.square_name(first.to_square)
    piece = chess.piece_name(board.piece_type_at(first.from_square))
    end = replay(board, moves)
    if end.is_checkmate():
        return "The king has no legal escape at the end of this line."
    if len(moves) > 1:
        after = replay(board, moves[:1])
        reply = after.parse_uci(moves[1])
        if after.is_capture(reply) and reply.to_square == first.to_square:
            return f"The {piece} on {dst} can be taken straight away. The reply is {move_words(after,moves[1])}."
        if after.gives_check(reply):
            return f"The reply comes with check: {move_words(after,moves[1])}. That takes precedence over any slower plan."
        if board.gives_check(first):
            return f"In the searched line the check is answered by {move_words(after,moves[1])}."
    if board.is_castling(first):
        return "Castling changes where both the king and rook can operate."
    if board.is_capture(first):
        victim = (
            "pawn"
            if board.is_en_passant(first)
            else chess.piece_name(board.piece_type_at(first.to_square))
        )
        return (
            f"The {victim} on {dst} comes off the board."
            if not board.is_en_passant(first)
            else "The pawn is removed en passant."
        )
    after = replay(board, moves[:1])
    targets = after.attacks(first.to_square) & chess.SquareSet(
        after.occupied_co[after.turn]
    )
    if targets:
        return f"From {dst}, the {piece} attacks {', '.join(chess.square_name(s) for s in targets)}."
    if len(moves) > 1:
        return f"Watch the other side’s answer: {move_words(after,moves[1])}."
    return f"The {piece} takes up a new post on {dst}."
