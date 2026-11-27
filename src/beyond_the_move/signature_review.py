"""Replay the cut, verify evidence against its root, and bind each spoken turn to its shot."""

import chess
from .storage import VALIDATE
from .strategy import diagram, replay, balance
from .agents.investigators import (
    consequence,
    peer_verdict,
    move_words,
)
from .agents.commentary import discussion_turns
from .signature_scenes import blocks
from .signature import settings


def require(ok, message):
    if not ok:
        raise ValueError(message)


def validate(game, a, plan):
    VALIDATE(plan)
    cfg = settings(plan["settings"])
    rows = a["rows"]
    positions = {p["id"]: chess.Board(p["fen"]) for p in game["positions"]}
    traces = {t["id"]: t for t in plan["tools"]}
    require(
        len(traces) == len(plan["tools"]) <= cfg["tool_calls"],
        "Tool budget or duplicate evidence",
    )
    require(
        plan["usage"]["engine_calls"] <= cfg["engine_calls"]
        and plan["usage"]["reserved_tokens"] <= cfg["tokens"],
        "Agent budget exceeded",
    )
    for trace in traces.values():
        require(trace["position"] in positions, "Missing tool position")
        if trace["status"] == "ok" and trace["name"] in (
            "analyze_position",
            "analyze_candidate_move",
            "get_candidate_moves",
        ):
            res = trace["result"]
            root = positions[trace["position"]]
            for c in res if isinstance(res, list) else [res]:
                require(c["uci"] == c["pv"][0], "Invalid search evidence")
                replay(root, c["pv"])

    def evidence(obj, ref):
        ids = obj["evidence"]
        require(
            bool(ids)
            and all(
                k in traces
                and traces[k]["status"] == "ok"
                and traces[k]["position"] == ref
                for k in ids
            ),
            "Unresolved evidence",
        )
        return [traces[k] for k in ids]

    for comp in plan["parallel"]:
        ref = comp["origin"]
        i = int(ref[1:])
        b = positions[ref]
        row = rows[i]
        require(
            comp["actual"]
            == [p["uci"] for p in game["mainline"][i : i + len(comp["actual"])]]
            and comp["actual"]
            and comp["alternative"]
            and comp["actual"][0] != comp["alternative"][0],
            "Invalid game or alternative lane",
        )
        source_lines = (
            plan["annotations"].get(ref, {}).get("lines", [])
            if comp["source"] == "PGN variation"
            else [
                v["moves"]
                for v in a["variations"]
                if v["origin"] == ref and v["id"] == comp["id"]
            ]
        )
        require(
            len(comp["actual"]) <= 2
            and any(line[:3] == comp["alternative"] for line in source_lines),
            "Split continuation has no verified source",
        )
        left = replay(b, comp["actual"])
        right = replay(b, comp["alternative"])
        require(
            comp["endpoints"]
            == dict(
                actual=left.fen(),
                alternative=right.fen(),
                material_delta=balance(right) - balance(left),
            ),
            "Incorrect split endpoints",
        )
        items = evidence(comp, ref)
        candidates = [
            t["result"] for t in items if t["name"] == "analyze_candidate_move"
        ] or row["candidates"]
        require(
            any(
                c["uci"] == comp["alternative"][0]
                and c["score"] == comp["alternative_score"]
                and c["depth"] == comp["alternative_depth"]
                for c in candidates
            ),
            "Wrong alternative evaluation",
        )
        require(
            (comp["actual_score"], comp["actual_depth"])
            == (row["played"]["score"], row["played"]["depth"]),
            "Wrong actual evaluation",
        )
        require(
            comp["lesson"] == consequence(b, comp["alternative"]),
            "Unsupported comparison lesson",
        )
    for c in plan["discussions"]:
        ref = c["origin"]
        row = rows[int(ref[1:])]
        require(
            1 <= c["rounds"] <= cfg["rounds"]
            and [f["role"] for f in c["findings"]] == ["alex", "sam"],
            "Invalid collaboration",
        )
        for f in c["findings"]:
            evidence(f, ref)
            require(
                any(
                    cand["uci"] == f["candidate"]
                    and cand["score"] == f["score"]
                    and cand["pv"][:4] == f["line"]
                    for cand in row["candidates"]
                ),
                "Unsupported commentator candidate",
            )
            require(
                f["observation"] == consequence(positions[ref], f["line"]),
                "Unsupported commentator conclusion",
            )
        require(
            c["verdict"]
            == peer_verdict(
                positions[ref], c["findings"], c["reviews"], traces.values()
            ),
            "Unsupported peer verdict",
        )

        require(
            c["dialogue"]
            == discussion_turns(
                positions[ref],
                c["findings"],
                row["best"],
                c["verdict"],
                c["unresolved"],
            ),
            "Unsupported dialogue",
        )
        for v in c["reviews"]:
            trace = traces.get(v["evidence"], {})
            findings = {f["role"]: f for f in c["findings"]}
            require(
                v["by"] != v["of"]
                and trace.get("position") == ref
                and trace.get("status") == "ok",
                "Unsupported peer review",
            )
            own, peer = findings[v["by"]], findings[v["of"]]
            if own["candidate"] == peer["candidate"]:
                require(
                    v["decision"] == "agree" and v["evidence"] == peer["evidence"][1],
                    "Unverified agreement",
                )
            else:
                require(
                    v["decision"] == "checked candidate"
                    and trace["name"] == "analyze_candidate_move"
                    and trace["actor"] == v["by"]
                    and trace["args"]["uci"] == peer["candidate"],
                    "Unverified comparison",
                )
    for c in plan["investigations"]:
        ref = c["origin"]
        i = int(ref[1:])
        b = positions[ref]
        require(
            c["actual"] == [game["mainline"][i]["uci"]] and c["target"] == f"p{i+1}",
            "Wrong detective target",
        )
        items = evidence(c, ref)
        candidate = next(
            t["result"] for t in items if t["name"] == "analyze_candidate_move"
        )
        require(
            candidate["pv"][:3] == c["alternative"]
            and candidate["depth"] == c["depth"]
            and candidate["score"] == c["score"],
            "Unverified counterfactual",
        )
        require(
            c["immediate"] == consequence(b, rows[i]["played"]["pv"][:3]),
            "Unsupported immediate cause",
        )
        require(
            c["lesson"]
            == f"Compare the game move with {move_words(b,c['alternative'][0])}. "
            + consequence(b, c["alternative"])
            and c["confidence"] == "verified moves; finite-depth comparison"
            and c["limitations"]
            == "The earlier position establishes context. Causation beyond the searched lines is uncertain.",
            "Unsupported detective conclusion",
        )
        history = next(
            t["result"] for t in items if t["name"] == "get_position_history"
        )
        require(
            c["examined"] == [h["position"] for h in history] + [c["target"]],
            "Unverified history",
        )
        for clue in c["contributors"]:
            j = int(clue["position"][1:])
            s = chess.parse_square(clue["square"])
            require(
                clue["position"] in c["examined"]
                and j < i
                and not any(
                    clue["square"] in (m["uci"][:2], m["uci"][2:4])
                    for m in game["mainline"][j:i]
                )
                and j > 0
                and game["mainline"][j - 1]["uci"][2:4] == clue["square"]
                and positions[clue["position"]].piece_at(s) == b.piece_at(s),
                "Unverified earlier contribution",
            )
            expected = f"The {chess.piece_name(b.piece_type_at(s))} reached {clue['square']} here and occupies it at the decision."
            require(
                clue["observation"] == expected, "Unsupported retrospective conclusion"
            )
    for item in plan["maps"]:
        d = item["diagram"]
        i = int(item["origin"][1:])
        require(
            d["moves"] == [m["uci"] for m in game["mainline"][i : i + len(d["moves"])]],
            "Map is not anchored to the recorded game",
        )
        require(
            diagram(positions[item["origin"]], d["kind"], d["moves"]) == d,
            "Invalid strategic map",
        )
    for key, flag, limit in (
        ("parallel", "parallel", "max_splits"),
        ("discussions", "dual", "max_discussions"),
        ("investigations", "detective", "max_cases"),
        ("maps", "strategic", "max_maps"),
    ):
        require(
            len(plan[key]) <= (cfg[limit] if cfg[flag] else 0), "Feature limit violated"
        )


def validate_cut(game, plan, script, board):
    VALIDATE(board)
    expected = {b["id"]: b for b in blocks(game, plan)}
    beats = {b["id"]: b for b in script["beats"]}
    actual = [sc for sc in board["scenes"] if "signature" in sc]
    require(
        len(actual) == len(expected) and {s["id"] for s in actual} == set(expected),
        "Missing signature scene",
    )
    for sc in actual:
        b = expected[sc["id"]]
        require(
            sc["kind"] == b["kind"] and sc["entry"] == sc["exit"] == b["origin"],
            "Signature cursor failed to restore",
        )
        require(
            len(sc["signature"]["shots"])
            == len(sc["beats"])
            == len(b["turns"])
            == len(sc["events"]),
            "Missing timed shot",
        )
        for j, (t, shot, event, key) in enumerate(
            zip(b["turns"], sc["signature"]["shots"], sc["events"], sc["beats"])
        ):
            require(
                key == f"{b['id']}-{j}"
                and event["anchor"] == key + ".start"
                and shot == dict(t["shot"], anchor=event["id"], speaker=t["speaker"]),
                "Invalid shot or timing",
            )
            require(
                beats[key]["speaker"] == t["speaker"]
                and beats[key]["spoken"] == t["text"],
                "Signature narration diverged from verified evidence",
            )
