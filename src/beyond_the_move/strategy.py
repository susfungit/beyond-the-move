"""Position-derived overlays. Square influence describes geometry, never tactical safety."""

from collections import Counter
import chess
from .positions import inspect
from .relationships import VALUE

KINDS = (
    "control",
    "mobility",
    "defenders",
    "king_zone",
    "pawn_change",
    "pawn_support",
    "coordination",
    "route",
    "files",
    "comparison",
    "threat_evolution",
    "compensation",
)


def balance(board):
    return sum(
        (1 if p.color else -1) * VALUE[p.piece_type]
        for p in board.piece_map().values()
        if p.piece_type != chess.KING
    )


def replay(board, moves):
    state = board.copy()
    for u in moves:
        if state.is_game_over() or not isinstance(u, str) or u == "0000":
            raise ValueError("Invalid continuation")
        state.push(state.parse_uci(u))
    return state


def diagram(board, kind, moves=()):
    if kind not in KINDS:
        raise ValueError("Unknown map")
    after = replay(board, moves)
    names = chess.square_name
    side = board.turn
    squares = []
    links = []
    weights = {}

    def mark(s, value=1):
        n = names(s)
        squares.append(n)
        weights[n] = value

    labels = {
        "control": "Control of the center",
        "mobility": "Legal destinations for the side to move",
        "defenders": "Friendly pieces defending one another",
        "king_zone": "Pressure around the king",
        "pawn_change": "How the pawn structure changes",
        "pawn_support": "Squares without friendly pawn control",
        "coordination": "Pieces sharing a target",
        "route": "A route in the continuation",
        "files": "Open and semi-open files",
        "comparison": "Which squares changed?",
        "threat_evolution": "New attacks in the continuation",
        "compensation": "Material and piece activity",
    }
    meaning = "geometric"
    if kind == "control":
        for s in chess.SQUARES:
            if chess.square_file(s) in range(2, 6) and chess.square_rank(s) in range(
                2, 6
            ):
                n = len(after.attackers(chess.WHITE, s)) - len(
                    after.attackers(chess.BLACK, s)
                )
                if n:
                    mark(s, n)
    elif kind == "mobility":
        meaning = "legal"
        groups = Counter(m.from_square for m in board.legal_moves)
        if groups:
            src = max(groups, key=groups.get)
            for s in sorted(
                {m.to_square for m in board.legal_moves if m.from_square == src}
            ):
                mark(s)
            labels[kind] = f"Legal moves from {names(src)}"
    elif kind in ("defenders", "coordination"):
        for target in chess.scan_forward(
            board.occupied_co[side if kind == "defenders" else not side]
        ):
            sources = list(board.attackers(side, target))
            if len(sources) >= (1 if kind == "defenders" else 2):
                for s in sources[:2]:
                    links.append([names(s), names(target)])
                if len(links) >= 2:
                    break
    elif kind == "king_zone":
        king = board.king(side)
        for s in board.attacks(king) | chess.SquareSet([king]):
            n = len(board.attackers(not side, s))
            if n:
                mark(s, n)
    elif kind == "pawn_support":
        for s in chess.SQUARES:
            if chess.square_rank(s) in (3, 4) and not board.attackers(
                side, s
            ) & board.pieces(chess.PAWN, side):
                mark(s)
    elif kind == "files":
        for file in range(8):
            pawns = board.pawns & chess.BB_FILES[file]
            if not pawns or not pawns & board.occupied_co[side]:
                for rank in range(8):
                    mark(chess.square(file, rank), 1 if not pawns else -1)
    elif kind == "route":
        meaning = "legal sequence"
        for u in moves[:4]:
            links.append([u[:2], u[2:4]])
    elif kind in ("comparison", "pawn_change"):
        meaning = "position change"
        for s in chess.SQUARES:
            if board.piece_at(s) != after.piece_at(s) and (
                kind == "comparison"
                or chess.PAWN in (board.piece_type_at(s), after.piece_type_at(s))
            ):
                mark(s)
    elif kind == "threat_evolution":
        old = inspect(board.fen())["geometric_attacks"]
        new = inspect(after.fen())["geometric_attacks"]
        for src in new:
            for dst in sorted(set(new[src]) - set(old.get(src, []))):
                p = after.piece_at(chess.parse_square(dst))
                if p and p.color != after.piece_at(chess.parse_square(src)).color:
                    links.append([src, dst])
        links = links[:3]
    else:
        meaning = "material and geometry"
        active = sum(
            len(after.attacks(s)) for s in chess.scan_forward(after.occupied_co[side])
        )
        labels[kind] = (
            f"White material {balance(board):+d} to {balance(after):+d}; {chess.COLOR_NAMES[side]} pieces reach {active} squares counting overlaps"
        )
        for s in chess.SQUARES:
            if board.piece_at(s) != after.piece_at(s):
                mark(s)
    return dict(
        kind=kind,
        meaning=meaning,
        title=labels[kind],
        squares=squares,
        links=links,
        weights=weights,
        moves=list(moves),
    )
