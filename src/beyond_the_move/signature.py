"""Edition-three production policy, selective agent context and attested evidence."""

import io
import time
import math
import chess
import chess.pgn
from .agent_tools import Tools, LimitReached
from .educational import utility
from .agents.investigators import (
    collaborate,
    investigate,
    explore,
    consequence,
)
from .strategy import diagram, KINDS

CATEGORIES = (
    "opening understanding",
    "tactical awareness",
    "calculation",
    "defensive thinking",
    "strategic planning",
    "endgame technique",
)
DEFAULTS = dict(
    parallel=True,
    dual=True,
    detective=True,
    explorer=True,
    strategic=True,
    cinematic=True,
    sound=True,
    map_kinds=list(KINDS),
    focus="alternative",
    max_splits=2,
    max_discussions=2,
    max_cases=1,
    max_maps=3,
    mode="synchronized",
    rounds=2,
    tool_calls=64,
    engine_calls=6,
    depth=20,
    lookback=8,
    seconds=45,
    search_seconds=2,
    tokens=0,
    agent_backend="local",
    categories=list(CATEGORIES),
    personalities={"alex": "forcing", "sam": "positional"},
    voices={"alex": "Daniel", "sam": "Karen"},
)


def settings(values):
    if not isinstance(values, dict) or set(values) - DEFAULTS.keys():
        raise ValueError("Unknown signature settings")
    cfg = DEFAULTS | values
    for key in (
        "parallel",
        "dual",
        "detective",
        "explorer",
        "strategic",
        "cinematic",
        "sound",
    ):
        if type(cfg[key]) != bool:
            raise ValueError("Expected boolean: " + key)
    for k, low, high in (
        ("max_splits", 0, 6),
        ("max_discussions", 0, 6),
        ("max_cases", 0, 4),
        ("max_maps", 0, 12),
        ("rounds", 1, 2),
        ("tool_calls", 0, 300),
        ("engine_calls", 0, 32),
        ("depth", 1, 32),
        ("lookback", 1, 40),
        ("seconds", 1, 300),
        ("search_seconds", 1, 15),
        ("tokens", 0, 100000),
    ):
        if type(cfg[k]) != int or not low <= cfg[k] <= high:
            raise ValueError("Invalid signature setting: " + k)
    if (
        cfg["focus"] not in ("actual", "both", "alternative")
        or cfg["mode"] not in ("synchronized", "sequential")
        or cfg["agent_backend"] not in ("local", "provider")
    ):
        raise ValueError("Invalid mode")
    for k in ("voices", "personalities"):
        if (
            not isinstance(cfg[k], dict)
            or set(cfg[k]) != {"alex", "sam"}
            or not all(isinstance(x, str) and x.strip() for x in cfg[k].values())
        ):
            raise ValueError("Expected Alex and Sam " + k)
    if cfg["dual"] and cfg["voices"]["alex"] == cfg["voices"]["sam"]:
        raise ValueError("Choose distinct commentator voices")
    if set(cfg["personalities"].values()) - {"forcing", "positional"}:
        raise ValueError("Invalid commentator approach")
    if not isinstance(cfg["categories"], list) or set(cfg["categories"]) - set(
        CATEGORIES
    ):
        raise ValueError("Invalid challenge category")
    if not isinstance(cfg["map_kinds"], list) or set(cfg["map_kinds"]) - set(KINDS):
        raise ValueError("Invalid map kinds")
    return cfg


def category(q, rows):
    if q["type"] == "mate":
        return "calculation"
    if q["type"] in ("threat", "defense"):
        return "defensive thinking"
    if q["type"] == "tactic":
        return "tactical awareness"
    return {"opening": "opening understanding", "endgame": "endgame technique"}.get(
        rows[q["index"]]["phase"], "strategic planning"
    )


def source_notes(text):
    root = chess.pgn.read_game(io.StringIO(text))
    notes = {}
    for i, node in enumerate([root, *root.mainline()]):
        lines = []
        for branch in node.variations[1:]:
            moves = [branch.move.uci(), *(m.uci() for m in branch.mainline_moves())]
            lines.append(moves[:5])
        if lines or node.comment.strip():
            notes[f"p{i}"] = dict(
                lines=lines,
                comment=node.comment.strip(),
                annotator=root.headers.get("Annotator", "PGN annotator"),
            )
    return notes


def rank_decisions(game, a, notes):
    return sorted(
        range(len(a["rows"])),
        key=lambda i: -(
            a["rows"][i]["importance"]
            + 0.18 * bool(notes.get(f"p{i}", {}).get("lines"))
            + 0.1 * bool(game["mainline"][i]["nags"])
        ),
    )


def narrative(game, a, ranking):
    rows = a["rows"]
    limit = len(rows)
    best = next(
        (
            i
            for i in ranking
            if any("material" in r for r in rows[i]["importance_reasons"])
        ),
        None,
    )
    last = chess.Board(game["positions"][-1]["fen"])
    scores = [utility(row["pre"]) for row in rows]
    winner = {"1-0": 1, "0-1": -1}.get(game["result"])
    if winner and sum(value * winner <= -200 for value in scores) >= 3:
        theme = "The comeback"
        hook = "When a position turns against you, which decisions still give the opponent a problem to solve?"
    elif (
        game["result"] == "1/2-1/2" and sum(abs(value) >= 250 for value in scores) >= 3
    ):
        theme = "Finding a way to hold"
        hook = "Which defensive choice would you trust when the stronger side still has work to do?"
    elif rows[-1]["phase"] == "endgame" and not last.is_checkmate():
        theme = "The race in the endgame"
        hook = (
            "When the queens leave the board, which piece can still change the result?"
        )
    elif best is not None:
        theme = "Material against the initiative"
        hook = (
            "Would you take the offered material if your opponent got the next check?"
        )
    else:
        theme = "The fight for active pieces"
        hook = "Which piece gets into the fight first, and what does the other side have time to do?"
    resolution = {
        "1-0": "White won",
        "0-1": "Black won",
        "1/2-1/2": "The game was drawn",
        "*": "The supplied score ends here",
    }[game["result"]]
    if last.is_checkmate():
        resolution += " by checkmate"
    return dict(
        theme=theme,
        hook=hook,
        conflict=(
            "Compare the initiative with the material on the board."
            if best is not None
            else "Watch which side can improve its least active piece."
        ),
        turning_points=[f"p{i}" for i in sorted(ranking[:3])],
        climax=f"p{ranking[0]}",
        resolution=resolution + ".",
        pacing="Breathe at decisions; keep routine moves concise.",
        momentum=[
            f"p{i+1}"
            for i in range(limit)
            if "evaluation swing" in rows[i]["importance_reasons"]
        ][:8],
    )


def map_for(game, i, used, kinds):
    board = chess.Board(game["positions"][i]["fen"])
    u = game["mainline"][i]["uci"]
    m = board.parse_uci(u)
    preferred = (
        (["king_zone", "defenders"] if board.is_check() else [])
        + (
            ["pawn_change", "files"]
            if board.piece_type_at(m.from_square) == chess.PAWN
            else []
        )
        + (["compensation", "threat_evolution"] if board.is_capture(m) else [])
        + ["coordination", "mobility", "control", "defenders", "files", "comparison"]
    )
    for k in sorted(dict.fromkeys([*preferred, *kinds]), key=lambda k: k in used):
        if k not in kinds:
            continue
        seq = (
            [u]
            if k
            in (
                "comparison",
                "compensation",
                "pawn_change",
                "threat_evolution",
                "route",
                "control",
            )
            else []
        )
        if k in ("route", "threat_evolution"):
            path = [m["uci"] for m in game["mainline"][i : i + 3]]
            if len(path) < 3 or (k == "route" and path[0][2:4] != path[2][:2]):
                continue
            seq = path
        d = diagram(board, k, seq)
        if d["squares"] or d["links"]:
            return dict(origin=f"p{i}", diagram=d)


def build(
    game, a, education, cfg, text, cache, executable, provider=None, target_seconds=510
):
    start = time.monotonic()
    tools = Tools(game, a, cfg, cache, executable)
    notes = source_notes(text)
    rank = rank_decisions(game, a, notes)
    rows = a["rows"]
    product = dict(
        schema_version="0.3",
        kind="signature",
        game_id=game["game_id"],
        settings=cfg,
        narrative=narrative(game, a, rank),
        parallel=[],
        discussions=[],
        investigations=[],
        maps=[],
        annotations=notes,
        challenge_categories={
            q["origin"]: category(q, rows) for q in education["challenges"]
        },
        runs=[],
    )
    allocated = 0
    corrections = []

    def select(agent, context, choices, default, objective):
        nonlocal allocated
        if cfg["agent_backend"] != "provider" or provider is None or cfg["tokens"] == 0:
            return default
        if not hasattr(provider, "choose"):
            raise ValueError(
                "Selected text provider lacks the candidate-choice interface"
            )
        packet = dict(
            position=context,
            objective=objective,
            choices=[
                dict(uci=c["uci"], pv=c["pv"][:3], score=c["score"]) for c in choices
            ],
        )
        forecast = provider.choice_bound(agent.instructions, packet)
        if allocated + forecast > cfg["tokens"] or time.monotonic() >= tools.deadline:
            return default
        allocated += forecast
        try:
            choice = provider.choose(
                agent.instructions,
                packet,
                min(15, max(0.1, tools.deadline - time.monotonic())),
            )
            selected = next((c for c in choices if c["uci"] == choice), None)
            if selected is None:
                raise ValueError("Choice was outside the verified candidate set")
            return selected
        except (KeyError, IndexError, TypeError) as error:
            corrections.append(
                dict(
                    role=agent.role,
                    position=context["id"],
                    reason=str(error),
                    action="local verified selection",
                )
            )
            return default
        except ValueError as error:
            if "budget" in str(error).lower() or "reservation" in str(error).lower():
                raise
            corrections.append(
                dict(
                    role=agent.role,
                    position=context["id"],
                    reason=str(error),
                    action="local verified selection",
                )
            )
            return default

    def run(role, index, fn, group):
        started = time.monotonic()
        try:
            if time.monotonic() >= tools.deadline:
                raise LimitReached("Time budget exhausted")
            item = fn()
            if item:
                product[group].append(item)
            reason = "evidence sufficient" if item else "insufficient evidence"
        except (LimitReached, TimeoutError, chess.engine.EngineTerminatedError) as exc:
            reason = str(exc)
        product["runs"].append(
            dict(
                role=role,
                position=f"p{index}",
                seconds=round(time.monotonic() - started, 5),
                termination=reason,
            )
        )

    # Duration is an editorial budget for optional segments; mandatory coverage wins.
    capacity = max(0, math.ceil(target_seconds / 45))

    def at_capacity():
        return (
            sum(
                len(product[k])
                for k in ("parallel", "discussions", "investigations", "maps")
            )
            >= capacity
        )

    chosen = set()
    lines = {line["origin"]: line for line in a["variations"]}
    if cfg["explorer"]:
        for ref, note in notes.items():
            i = int(ref[1:])
            if (
                i < len(rows)
                and note["lines"]
                and rows[i]["importance"] >= 0.4
                and ref not in lines
            ):
                lines[ref] = dict(
                    id=f"annotation-{i}", origin=ref, moves=note["lines"][0]
                )
    for line in sorted(
        lines.values(),
        key=lambda v: (
            not notes.get(v["origin"], {}).get("lines"),
            -rows[int(v["origin"][1:])]["importance"],
        ),
    ):
        i = int(line["origin"][1:])
        annotated = next(
            (
                l
                for l in notes.get(line["origin"], {}).get("lines", [])
                if l[0] != game["mainline"][i]["uci"]
            ),
            None,
        )
        if (
            at_capacity()
            or not cfg["parallel"]
            or len(product["parallel"]) >= min(cfg["max_splits"], capacity)
        ):
            break
        if len(line["moves"]) < 2 or (rows[i]["importance"] < 0.4 and not annotated):
            continue
        future = [q["index"] - i for q in education["challenges"] if q["index"] > i]
        actual = [p["uci"] for p in game["mainline"][i : i + min([2, *future])]]
        actor = "explorer" if cfg["explorer"] else "director"
        run(
            actor,
            i,
            lambda: explore(
                tools,
                line,
                actual,
                cfg["mode"],
                annotated if cfg["explorer"] else None,
                actor,
            ),
            "parallel",
        )
    # Investigate useful single-board lines too, independently of the layout toggle.
    product["explorations"] = []
    if cfg["explorer"]:
        for l in a["variations"]:
            i = int(l["origin"][1:])

            def inspect_line():
                line = tools.call(
                    "explorer", "validate_variation", l["origin"], moves=l["moves"]
                )
                b = chess.Board(game["positions"][i]["fen"])
                m = b.parse_uci(l["moves"][0])
                return dict(
                    origin=l["origin"],
                    line=l["moves"],
                    purpose=(
                        "forcing"
                        if b.gives_check(m) or b.is_capture(m)
                        else "defensive" if b.is_check() else "positional"
                    ),
                    point=consequence(b, l["moves"][:3]),
                    evidence=[line["evidence"]],
                )

            run("explorer", i, inspect_line, "explorations")
    if cfg["dual"]:
        fork_indices = {int(c["origin"][1:]) for c in product["parallel"]}
        for i in sorted(rank, key=lambda i: any(abs(i - j) < 2 for j in fork_indices)):
            if at_capacity() or len(product["discussions"]) >= min(
                cfg["max_discussions"], capacity
            ):
                break
            if (
                rows[i]["importance"] < 0.45
                or len(rows[i]["candidates"]) < 2
                or any(abs(i - j) < 4 for j in chosen)
            ):
                continue
            run(
                "collaboration",
                i,
                lambda: collaborate(tools, f"p{i}", cfg, select),
                "discussions",
            )
            chosen.add(i)
            if len(tools.history) >= cfg["tool_calls"]:
                break
    if cfg["detective"]:
        for i in sorted(
            rank,
            key=lambda j: (
                any(abs(j - k) < 2 for k in chosen),
                -(rows[j]["loss_cp"] or 0),
            ),
        ):
            if at_capacity() or len(product["investigations"]) >= min(
                cfg["max_cases"], capacity
            ):
                break
            if i < 2 or (rows[i]["loss_cp"] or 0) < education["settings"]["swing_cp"]:
                continue
            run(
                "detective",
                i,
                lambda: investigate(
                    tools,
                    i,
                    f"Why did the evaluation change after {game['mainline'][i]['san']}? Test an earlier clue and a different decision.",
                ),
                "investigations",
            )
            if len(tools.history) >= cfg["tool_calls"]:
                break
    used = set()
    if cfg["strategic"]:
        for i in rank:
            if at_capacity() or len(product["maps"]) >= min(cfg["max_maps"], capacity):
                break
            if any(abs(i - int(x["origin"][1:])) < 3 for x in product["maps"]):
                continue
            item = map_for(game, i, used, cfg["map_kinds"])
            if item:
                product["maps"].append(item)
                used.add(item["diagram"]["kind"])
    product["corrections"] = corrections
    product["tools"] = tools.history
    product["usage"] = dict(
        seconds=round(time.monotonic() - start, 5),
        tool_calls=len(tools.history),
        engine_calls=tools.searches,
        engine_seconds=round(
            sum(e["seconds"] for e in tools.history if e.get("cache") == "search"), 5
        ),
        reserved_tokens=allocated,
        input_tokens=getattr(provider, "choice_input_tokens", 0),
        output_tokens=getattr(provider, "choice_output_tokens", 0),
        estimated_usd=getattr(provider, "choice_usd", 0),
        rounds=sum(c["rounds"] for c in product["discussions"]),
    )
    return product
