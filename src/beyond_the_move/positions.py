"""Deterministic teaching evidence. Geometric pressure and legal captures are distinct."""

import chess


def inspect(fen):
    board = chess.Board(fen)
    attacks = {}
    pins = []
    for square, piece in board.piece_map().items():
        name = chess.square_name(square)
        attacks[name] = [chess.square_name(s) for s in board.attacks(square)]
        if board.is_pinned(piece.color, square):
            pins.append(name)
    pawns = {color: board.pieces(chess.PAWN, color) for color in chess.COLORS}
    files = [chess.square_file(square) for group in pawns.values() for square in group]
    return {
        "geometric_attacks": attacks,
        "pinned_to_king": pins,
        "open_files": [chess.FILE_NAMES[f] for f in range(8) if f not in files],
        "legal_captures_for_side_to_move": [
            m.uci() for m in board.generate_legal_captures()
        ],
        "in_check": board.is_check(),
        "checkmate": board.is_checkmate(),
    }


def supplements(game, analysis):
    moments = []
    for p, row in zip(game["mainline"], analysis["rows"], strict=True):
        candidates = row["candidates"]
        gap = None
        if len(candidates) > 1:
            scores = [v["score"].get("cp_white") for v in candidates[:2]]
            if None not in scores:
                gap = abs(scores[0] - scores[1])
        moments.append(
            {
                "ply": p["id"],
                "position": p["before"],
                "importance": row["importance"],
                "reasons": row["importance_reasons"],
                "top_two_gap_cp": gap,
            }
        )
    return {
        "schema_version": "0.1",
        "game_id": game["game_id"],
        "positions": {p["id"]: inspect(p["fen"]) for p in game["positions"]},
        "critical_moments": sorted(moments, key=lambda m: -m["importance"]),
        "evaluation_timeline": [analysis["rows"][0]["pre"]]
        + [r["post"] for r in analysis["rows"]],
    }
