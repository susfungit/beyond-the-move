"""Read-only capabilities for investigators. Every request has an owner and an evidence ID."""

import threading
import time
from pathlib import Path
import chess
import chess.engine
from . import chesswork, educational
from .relationships import witnesses
from .storage import digest, read, save, lock
from .strategy import diagram, replay, balance


class LimitReached(RuntimeError):
    pass


MAPS = {
    "get_square_control": "control",
    "get_piece_mobility": "mobility",
    "get_defensive_relationships": "defenders",
    "analyze_king_safety": "king_zone",
    "analyze_pawn_structure": "pawn_change",
    "analyze_piece_coordination": "coordination",
}
READ = {
    "get_position",
    "get_position_history",
    "get_position_evaluation",
    "get_candidate_moves",
    "get_principal_variation",
    "get_legal_moves",
    "compare_positions",
    "compare_variations",
    "validate_variation",
    "identify_tactical_patterns",
    "identify_defensive_resources",
    "find_forced_mate",
    *MAPS,
}
ROLES = ("alex", "sam", "detective", "explorer")
PERMISSIONS = {
    role: READ | {"analyze_position", "analyze_candidate_move"} for role in ROLES
}

PERMISSIONS["director"] = {"get_candidate_moves", "compare_variations"}


class Tools:
    def __init__(self, game, analysis, limits, cache, executable):
        self.game = game
        self.analysis = analysis
        self.limits = limits
        self.cache = Path(cache)
        self.executable = executable
        self.history = []
        self.mutex = threading.Lock()
        self.deadline = time.monotonic() + limits["seconds"]
        self.searches = 0

    def index(self, ref):
        if not isinstance(ref, str) or ref not in self.positions:
            raise ValueError("Unknown game position")
        return int(ref[1:])

    @property
    def positions(self):
        return {p["id"] for p in self.game["positions"]}

    def call(self, actor, name, ref, **params):
        if name not in PERMISSIONS.get(actor, ()):
            raise ValueError("Tool permission denied")
        i = self.index(ref)
        with self.mutex:
            if (
                len(self.history) >= self.limits["tool_calls"]
                or time.monotonic() >= self.deadline
            ):
                raise LimitReached("Investigation tool or time limit")
            record = dict(
                id="tool-" + str(len(self.history) + 1),
                actor=actor,
                name=name,
                position=ref,
                args=params,
                status="running",
            )
            self.history.append(record)
        start = time.monotonic()
        try:
            result = self._run(name, i, params, record)
            if time.monotonic() >= self.deadline:
                raise LimitReached("Investigation deadline reached")
            record.update(status="ok", result=result)
            return dict(evidence=record["id"], value=result)
        except Exception as exc:
            record.update(
                status=(
                    "limited"
                    if isinstance(exc, (LimitReached, TimeoutError))
                    else "error"
                ),
                error=str(exc),
            )
            raise
        finally:
            record["seconds"] = round(time.monotonic() - start, 5)

    def _run(self, name, i, p, trace):
        pos = self.game["positions"][i]
        board = chess.Board(pos["fen"])
        rows = self.analysis["rows"]
        row = rows[i] if i < len(rows) else None
        moves = p.get("moves", [])
        if not isinstance(moves, (list, tuple)) or len(moves) > 16:
            raise ValueError("Invalid line length")
        if name == "get_position":
            return dict(id=pos["id"], fen=board.fen(), recent=pos["path"][-4:])
        if name == "get_position_history":
            count = p.get("count", 4)
            if type(count) != int or not 0 <= count <= self.limits["lookback"]:
                raise ValueError("Invalid historical window")
            return [
                dict(position=x["id"], fen=x["fen"])
                for x in self.game["positions"][max(0, i - count) : i + 1]
            ]
        if name == "get_position_evaluation":
            return row["pre"] if row else rows[-1]["post"]
        if name == "get_legal_moves":
            return [m.uci() for m in board.legal_moves]
        if name == "validate_variation":
            return dict(
                end=replay(board, moves).fen(),
                san=board.variation_san([board_move(u) for u in moves]),
            )
        if name == "compare_positions":
            other = chess.Board(self.game["positions"][self.index(p["other"])]["fen"])
            return dict(
                changed=[
                    chess.square_name(s)
                    for s in chess.SQUARES
                    if board.piece_at(s) != other.piece_at(s)
                ],
                material_delta=balance(other) - balance(board),
            )
        if name == "compare_variations":
            if len(p["other"]) > 16:
                raise ValueError("Invalid line length")
            left, right = replay(board, moves), replay(board, p["other"])
            return dict(
                actual=left.fen(),
                alternative=right.fen(),
                material_delta=balance(right) - balance(left),
            )
        if name in MAPS:
            return diagram(board, MAPS[name], moves)
        if name == "identify_tactical_patterns":
            return witnesses(board, board.parse_uci(p["uci"]))
        if name == "identify_defensive_resources":
            return dict(
                in_check=board.is_check(),
                evasions=(
                    [m.uci() for m in board.legal_moves] if board.is_check() else []
                ),
                candidates=row["candidates"] if row else [],
            )
        if name == "find_forced_mate":
            n = p.get("distance", 1)
            if n not in (1, 2):
                raise ValueError("Bounded mate search supports one or two moves")
            return [
                m.uci()
                for m in board.legal_moves
                if educational.proves_mate(
                    replay(board, [m.uci()]).fen(), board.turn, 2 * n - 2
                )
            ]
        if row is None:
            raise ValueError("No search row at final game position")
        if name == "get_candidate_moves":
            return row["candidates"]
        if name == "get_principal_variation":
            return next(
                c["pv"]
                for c in [row["played"], *row["candidates"]]
                if c["uci"] == p["uci"]
            )
        depth = p.get("depth", self.limits["depth"])
        if type(depth) != int or not 1 <= depth <= self.limits["depth"]:
            raise LimitReached("Engine depth limit")
        uci = p.get("uci") if name == "analyze_candidate_move" else None
        if name == "analyze_candidate_move" and (not uci or uci == "0000"):
            raise ValueError("Missing candidate")
        if uci:
            board.parse_uci(uci)
        existing = [
            c
            for c in (
                row["candidates"] if not uci else [row["played"], *row["candidates"]]
            )
            if c["depth"] >= depth and (not uci or c["uci"] == uci)
        ]
        if existing:
            trace["cache"] = "main analysis"
            return existing[0]
        spec = self.analysis["engine"]
        path = self.cache / (
            digest([self.game["start_fen"], pos["path"], spec, depth, uci, "bounded-1"])
            + ".json"
        )
        with lock(path.with_suffix(".lock"), self.deadline):
            if path.exists():
                trace["cache"] = "disk"
                return read(path)
            with self.mutex:
                remaining = self.deadline - time.monotonic()
                if self.searches >= self.limits["engine_calls"] or remaining <= 0:
                    raise LimitReached("Engine budget exhausted")
                self.searches += 1
            engine = chess.engine.SimpleEngine.popen_uci(
                self.executable, timeout=max(0.1, min(remaining, 3))
            )
            try:
                engine.configure({"Threads": 1, "Hash": spec["hash_mb"]})
                state = replay(chess.Board(self.game["start_fen"]), pos["path"])
                limit = chess.engine.Limit(
                    depth=depth,
                    time=min(
                        self.limits["search_seconds"],
                        max(0.01, self.deadline - time.monotonic()),
                    ),
                )
                info = engine.analyse(
                    state, limit, root_moves=[state.parse_uci(uci)] if uci else None
                )
                line = [m.uci() for m in info["pv"]]
                replay(board, line)
                value = dict(
                    uci=line[0],
                    pv=line,
                    depth=info["depth"],
                    score=chesswork.score(info["score"]),
                )
                trace["cache"] = "search"
                save(path, value)
                return value
            finally:
                engine.quit()


def board_move(uci):
    return chess.Move.from_uci(uci)
