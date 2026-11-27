"""Independent, bounded investigators using only evidence returned by the shared tools."""

import time
from concurrent.futures import ThreadPoolExecutor
import chess
from ..agent_tools import LimitReached
from .evidence_language import move_words, consequence
from .commentary import discussion_turns
from ..educational import utility
from . import prompt


class Commentator:
    def __init__(self, role, personality):
        self.role = role
        self.instructions = prompt(role)
        self.personality = personality

    def investigate(self, tools, ref, objective, selector=None):
        start = time.monotonic()
        context = tools.call(self.role, "get_position", ref)
        board = chess.Board(context["value"]["fen"])
        choices = tools.call(self.role, "get_candidate_moves", ref)

        def priority(c):
            move = board.parse_uci(c["uci"])
            rank = choices["value"].index(c)
            forcing = int(board.is_capture(move)) + 2 * int(board.gives_check(move))
            penalty = abs(utility(c["score"]) - utility(choices["value"][0]["score"]))
            viable = penalty <= 120
            return (
                viable,
                (forcing if self.personality == "forcing" else 2 * (not forcing))
                - rank * 0.45,
                -penalty,
            )

        chosen = max(choices["value"], key=priority)
        if selector:
            chosen = selector(
                self, context["value"], choices["value"], chosen, objective
            )
        motif = tools.call(
            self.role,
            (
                "identify_tactical_patterns"
                if self.role == "alex"
                else "identify_defensive_resources"
            ),
            ref,
            uci=chosen["uci"],
        )
        return dict(
            role=self.role,
            position=ref,
            objective=objective,
            candidate=chosen["uci"],
            line=chosen["pv"][:4],
            score=chosen["score"],
            depth=chosen["depth"],
            evidence=[context["evidence"], choices["evidence"], motif["evidence"]],
            observation=consequence(board, chosen["pv"][:4]),
            seconds=round(time.monotonic() - start, 5),
        )

    def examine_peer(self, own, peer, tools):
        if own["candidate"] == peer["candidate"]:
            return dict(
                by=self.role,
                of=peer["role"],
                decision="agree",
                evidence=peer["evidence"][1],
            )
        result = tools.call(
            self.role,
            "analyze_candidate_move",
            own["position"],
            uci=peer["candidate"],
            depth=tools.limits["depth"],
        )
        return dict(
            by=self.role,
            of=peer["role"],
            decision="checked candidate",
            evidence=result["evidence"],
        )


def collaborate(tools, ref, config, selector=None):
    agents = [Commentator(r, config["personalities"][r]) for r in ("alex", "sam")]
    objective = "Which move pressures the opponent, and what reply tests that idea?"
    if (
        config["agent_backend"] == "local"
        and tools.limits["tool_calls"] - len(tools.history) >= 6
    ):
        with ThreadPoolExecutor(max_workers=2) as workers:
            futures = [
                workers.submit(a.investigate, tools, ref, objective, selector)
                for a in agents
            ]
            findings = [f.result() for f in futures]
    else:
        findings = [a.investigate(tools, ref, objective, selector) for a in agents]
    reviews = []
    rounds = 1
    different = findings[0]["candidate"] != findings[1]["candidate"]
    unresolved = []
    if config["rounds"] > 1:
        rounds += 1
        for index, agent in enumerate(agents):
            try:
                reviews.append(
                    agent.examine_peer(findings[index], findings[1 - index], tools)
                )
            except (LimitReached, TimeoutError) as e:
                unresolved.append(str(e))
                break
    elif different:
        unresolved.append("No peer-review round remaining.")
    board = chess.Board(tools.game["positions"][int(ref[1:])]["fen"])
    verdict = peer_verdict(board, findings, reviews, tools.history)
    if different and verdict.startswith("Comparison unresolved") and not unresolved:
        unresolved.append(
            "The available peer searches do not establish a relative ranking."
        )
    return dict(
        origin=ref,
        rounds=rounds,
        findings=findings,
        reviews=reviews,
        verdict=verdict,
        unresolved=unresolved,
        dialogue=discussion_turns(
            board,
            findings,
            tools.analysis["rows"][int(ref[1:])]["best"],
            verdict,
            unresolved,
        ),
    )


def peer_verdict(board, findings, reviews, history):
    if findings[0]["candidate"] == findings[1]["candidate"]:
        return "Shared candidate."
    ids = {r["evidence"] for r in reviews}
    results = [
        t["result"]
        for t in history
        if t["id"] in ids
        and t["status"] == "ok"
        and t["name"] == "analyze_candidate_move"
    ]
    if len(results) != 2 or len({r["depth"] for r in results}) != 1:
        return "Comparison unresolved at this budget."
    values = [utility(r["score"]) for r in results]
    if values[0] == values[1]:
        return "The peer searches returned equal evaluations."
    best = max(results, key=lambda r: utility(r["score"]) * (1 if board.turn else -1))
    return f"Peer search prefers {best['uci']} at depth {best['depth']}."


def explore(tools, line, actual, mode, annotated=None, actor="explorer"):
    ref = line["origin"]
    branch = list(line["moves"][:3])
    b = chess.Board(tools.game["positions"][int(ref[1:])]["fen"])
    c = tools.call(actor, "get_candidate_moves", ref)
    candidate = next((x for x in c["value"] if x["uci"] == branch[0]), None)
    source = "Stockfish"
    evidence = [c["evidence"]]
    if annotated:
        sample = annotated[:3]
        root = tools.call(
            actor,
            "analyze_candidate_move",
            ref,
            uci=sample[0],
            depth=tools.limits["depth"],
        )
        candidate = root["value"]
        branch = sample
        source = "PGN variation"
        evidence.append(root["evidence"])
    comparison = tools.call(
        actor, "compare_variations", ref, moves=actual, other=branch
    )
    evidence.append(comparison["evidence"])
    row = tools.analysis["rows"][int(ref[1:])]
    return dict(
        id=line["id"],
        origin=ref,
        actual=actual,
        alternative=branch,
        actual_score=row["played"]["score"],
        actual_depth=row["played"]["depth"],
        alternative_score=candidate["score"],
        alternative_depth=candidate["depth"],
        source=source,
        mode=mode,
        evidence=evidence,
        lesson=consequence(b, branch),
        endpoints=comparison["value"],
    )


def investigate(tools, index, objective):
    ref = f"p{index}"
    target = f"p{index+1}"
    row = tools.analysis["rows"][index]
    origin = tools.call("detective", "get_position", ref)
    b = chess.Board(origin["value"]["fen"])
    played = row["played"]["uci"]
    alternate = next((x for x in row["candidates"] if x["uci"] != played), None)
    if not alternate:
        return None
    evidence = [origin["evidence"]]
    result = tools.call(
        "detective",
        "analyze_candidate_move",
        ref,
        uci=alternate["uci"],
        depth=tools.limits["depth"],
    )
    # Select the investigation lens and widen the history only when the objective needs it.
    if "king" in objective.lower() or b.is_check():
        lens = tools.call("detective", "analyze_king_safety", ref)
    elif "material" in objective.lower() or b.is_capture(b.parse_uci(played)):
        lens = tools.call("detective", "identify_tactical_patterns", ref, uci=played)
    else:
        lens = tools.call("detective", "get_defensive_relationships", ref)
    evidence.append(lens["evidence"])
    window = (
        tools.limits["lookback"] if lens["value"] else min(3, tools.limits["lookback"])
    )
    history = tools.call(
        "detective", "get_position_history", ref, count=min(index, window)
    )
    evidence.extend([result["evidence"], history["evidence"]])
    examined = [p["position"] for p in history["value"]] + [target]
    relevant = {played[:2], played[2:4], alternate["uci"][:2], alternate["uci"][2:4]}
    for u in row["played"]["pv"][1:3]:
        relevant.update((u[:2], u[2:4]))
    contributors = []
    for p in reversed(history["value"][1:]):
        j = int(p["position"][1:])
        previous = tools.game["mainline"][j - 1]
        square = previous["uci"][2:4]
        state = chess.Board(p["fen"])
        if (
            j < index
            and square in relevant
            and not any(
                square in (m["uci"][:2], m["uci"][2:4])
                for m in tools.game["mainline"][j:index]
            )
            and state.piece_at(chess.parse_square(square))
            == b.piece_at(chess.parse_square(square))
        ):
            contributors.append(
                dict(
                    position=p["position"],
                    square=square,
                    observation=f"The {chess.piece_name(state.piece_type_at(chess.parse_square(square)))} reached {square} here and occupies it at the decision.",
                )
            )
            break
    return dict(
        origin=ref,
        target=target,
        objective=objective,
        examined=examined,
        contributors=contributors,
        immediate=consequence(b, row["played"]["pv"][:3]),
        actual=[played],
        alternative=result["value"]["pv"][:3],
        score=result["value"]["score"],
        depth=result["value"]["depth"],
        evidence=evidence,
        confidence="verified moves; finite-depth comparison",
        limitations="The earlier position establishes context. Causation beyond the searched lines is uncertain.",
        lesson=f"Compare the game move with {move_words(b,alternate['uci'])}. "
        + consequence(b, result["value"]["pv"][:3]),
        visualizations=["rewind", "decision", "alternative", "return"],
    )
