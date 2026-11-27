import re
from collections import Counter

import chess
from ..chesswork import opera, spoken_move
from ..storage import artifact
from . import prompt
from .evidence_language import move_words, consequence
from ..strategy import replay


def script(game, coach, story, provider, education=None, *, signature_edition=False):
    notes = {m: v["explanation"] for m, v in coach["notes"].items()}
    revised = provider.generate(prompt("commentary"), notes)
    if (
        not isinstance(revised, dict)
        or set(revised) != set(notes)
        or not all(isinstance(v, str) and 8 <= len(v) <= 700 for v in revised.values())
    ):
        from .review import ScriptError

        raise ScriptError("Provider omitted or malformed move explanations")
    if revised != notes and not getattr(provider, "is_replay", False):
        # Reject recycled provider prose at the sentence level even when the
        # surrounding move-specific wording differs. Keep the verified local note.
        phrases = {
            key: {
                part.strip().casefold()
                for part in re.split(r"[.!?]+", text)
                if len(part.split()) >= 5
            }
            for key, text in revised.items()
        }
        counts = Counter(part for group in phrases.values() for part in group)
        revised = {
            key: notes[key] if any(counts[part] > 1 for part in phrases[key]) else text
            for key, text in revised.items()
        }
    beats = []

    def add(key, text, plies=(), evidence=(), kind="teaching"):
        claims = (
            [dict(id=key + "-claim", kind=kind, text=text, evidence=list(evidence))]
            if evidence
            else []
        )
        beats.append(
            dict(
                id=key,
                speaker="narrator",
                covered_plies=list(plies),
                claims=claims,
                display=text,
                spoken=text,
            )
        )

    pilot = opera(game) and education is None
    if education:
        add(
            "hook",
            "Which change on the board matters most: a new threat, a defender disappearing, or a line opening toward the king? Look for the moment when your answer changes.",
        )
        white, black = (game["tags"].get(color, "?") for color in ("White", "Black"))
        add(
            "intro",
            (
                f"{white} has White and {black} has Black. Our theme today is {story['theme'].lower()}."
                if "?" not in (white, black)
                else "Start by looking at the center and the two kings."
            ),
        )
    elif pilot:
        add(
            "hook",
            "One knight stands between a rook and the back rank. What would you give up to make that knight move? Keep the question in mind. Before we reach that position, watch how White brings every piece into play.",
        )
        add(
            "intro",
            "Paris, eighteen fifty eight. Paul Morphy has White. The Duke of Brunswick and Count Isouard are choosing Black’s moves together. Our story begins with two pawns facing each other in the center.",
            evidence=["opera_score"],
            kind="historical",
        )
    else:
        add(
            "hook",
            story["theme"] + ". Watch how the choices change as the game unfolds.",
        )
        add("intro", "We begin from the starting position supplied in the game record.")
    for i, p in enumerate(game["mainline"]):
        board = chess.Board(game["positions"][i]["fen"])
        move = chess.Move.from_uci(p["uci"])
        label = spoken_move(board, move)
        explanation = revised[p["id"]]
        if education:
            from ..audio import sentences

            moment = education["moments"][i]
            critical = moment["importance"] >= education["settings"]["critical"]
            if not critical:
                phrases = sentences(explanation)
                count = 2 if signature_edition and phrases[0].endswith("?") else 1
                explanation = " ".join(phrases[:count])
            if critical or i % 3 == 0 or moment["visual"]["kind"] == "comparison":
                witness = moment["visual"]["label"]
                if signature_edition and (
                    moment["visual"]["kind"] == "comparison"
                    or ("check" in witness.lower() and "check" in explanation.lower())
                ):
                    witness = ""
                if witness and witness.lower() not in explanation.lower():
                    explanation += " " + witness
        add(
            p["id"],
            label[0].upper() + label[1:] + ". " + explanation,
            [p["id"]],
            coach["notes"][p["id"]]["evidence"],
            "board",
        )
    for line in coach["variations"]:
        state = chess.Board(game["positions"][int(line["origin"][1:])]["fen"])
        origin = int(line["origin"][1:])
        actual = game["mainline"][origin]
        fork = f"{actual['side'].capitalize()}’s move {actual['fullmove']}"
        add(
            line["id"] + "-in",
            (
                "What if the other move were played here? Follow this possible continuation on the same board."
                if pilot
                else f"At {fork}, there was another way to play the position. Here is Stockfish’s continuation."
            ),
        )
        for j, u in enumerate(line["moves"]):
            move = chess.Move.from_uci(u)
            spoken = spoken_move(state, move)
            comment = ""
            if education and j == len(line["moves"]) - 1:
                from ..relationships import witnesses

                facts = witnesses(state, move)
                effect = next(
                    (
                        f
                        for f in facts
                        if f["kind"]
                        in (
                            "king_safety",
                            "fork",
                            "pin",
                            "discovery",
                            "defense",
                            "attack",
                            "pawn_structure",
                            "control",
                            "activity",
                        )
                    ),
                    None,
                )
                if effect:
                    comment = " " + effect["label"]
            if pilot and j == 0:
                comment = (
                    " Black recovers the pawn immediately. What does this open on the d file?"
                    if line["origin"] == "p7"
                    else " White collects the pawn. Now watch for a reply with check that changes the rhythm."
                )
            add(
                line["id"] + f"-{j}",
                spoken.capitalize() + "." + comment,
                evidence=[line["id"]],
                kind="engine",
            )
            state.push(move)
        add(
            line["id"] + "-out",
            (
                "Back to the game. Compare the decision the players actually made."
                if pilot
                else f"Back to the position before {fork}. Watch what happened in the game."
            ),
        )
    if education:
        from .education import lesson_cards

        for q in education["challenges"]:
            i = q["index"]
            pos = chess.Board(game["positions"][i]["fen"])
            key = f"v{i}q"
            add(f"q{i}", q["question"] + " Pause here if you want more time.")
            add(key + "-in", "Let’s test the answer on the board.")
            for j, u in enumerate(q["line"]):
                move = pos.parse_uci(u)
                words = spoken_move(pos, move)
                add(
                    f"{key}-{j}",
                    words[0].upper()
                    + words[1:]
                    + "."
                    + (" " + q["explanation"] if j == 0 else ""),
                    evidence=[f"fact-m{i+1}"],
                    kind="engine",
                )
                pos.push(move)
            add(key + "-out", "Return to the decision in the game.")
        for i, card in enumerate(lesson_cards(game, education), 1):
            add(
                f"lesson-{i}",
                card["example"] + " " + card["guidance"],
                evidence=["fact-" + card["ply"]],
            )
        add(
            "close",
            (
                "Follow the evaluation across the game, and revisit the decisions where your own assessment changed."
                if education["settings"]["evaluation_mode"] != "hidden"
                else "Revisit the decision you found hardest and try explaining the move in your own words."
            ),
        )
        return artifact("commentary", game["game_id"], locale="en", beats=beats)
    questions = (
        {
            12: "Where can the queen support the bishop on f7 and also attack the pawn on b7?",
            18: "The bishop is under attack. Can White answer by capturing with a different piece?",
            30: "How can White draw the knight away from the d file?",
        }
        if pilot
        else {}
    )
    for idx in questions:
        add(f"q{idx}", questions[idx] + " Pause here if you would like more time.")
    add(
        "close",
        "Here are the lessons to take into your next game. "
        + " ".join(x["text"] for x in story["lessons"])
        + (
            " How many of the three positions did you solve?"
            if pilot
            else " Which decision would you revisit?"
        ),
        evidence=[e for l in story["lessons"] for e in l["evidence"]],
    )
    return artifact("commentary", game["game_id"], locale="en", beats=beats)


def discussion_turns(board, findings, best, verdict, unresolved):
    a, s = findings
    different = a["candidate"] != s["candidate"]
    first = f"What about {move_words(board,a['candidate'])}? " + a["observation"]
    if different:
        second = (
            f"I’d compare that with {move_words(board,s['candidate'])}. "
            + s["observation"]
        )
    elif len(s["line"]) >= 3:
        after = replay(board, s["line"][:2])
        second = (
            f"Follow it one move further. After the reply, {move_words(after,s['line'][2])}. "
            + consequence(after, s["line"][2:])
        )
    else:
        second = (
            f"I reach the same choice. From this position the search prefers {move_words(board,s['candidate'])}."
            if best == s["candidate"]
            else "I reach the same candidate. The position after the reply is the one to assess."
        )
    if different and verdict.startswith("Peer search prefers"):
        chosen = verdict.split()[3]
        second += (
            " Of the two, the deeper comparison favors "
            + move_words(board, chosen)
            + "."
        )
    elif different and unresolved:
        second += " The search leaves the ranking open."
    return [
        dict(speaker="alex", text=first, evidence=a["evidence"]),
        dict(speaker="sam", text=second, evidence=s["evidence"]),
    ]
