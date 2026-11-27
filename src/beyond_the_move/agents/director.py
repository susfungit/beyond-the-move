from ..audio import sentences
from ..chesswork import opera
from ..storage import artifact, VALIDATE
from .education import chapter_breaks, lesson_cards, solution_lines
from . import prompt


def storyboard(game, analysis, script, challenge_count=3, education=None):
    prompt("director")
    scenes = []

    def scene(
        key,
        kind,
        chapter,
        entry,
        exit,
        beat,
        action="hold",
        move=None,
        line=None,
        label="",
        squares=(),
        pause=300,
    ):
        lane = "alternative" if kind == "variation" else "game"
        events = [
            dict(
                id=key + "-event",
                kind=action,
                anchor=beat + ".start",
                lane=lane,
                position=entry,
                move=move,
                line=line,
                squares=list(squares),
                label=label,
            )
        ]
        scenes.append(
            dict(
                id=key,
                kind=kind,
                chapter=chapter,
                entry=entry,
                exit=exit,
                beats=[beat],
                events=events,
                evaluation="hidden",
                transition="cut",
                pause_ms=pause,
            )
        )

    speech = {b["id"]: sentences(b["spoken"]) for b in script["beats"]}
    pilot = opera(game) and education is None
    scene(
        "hook",
        "hook",
        "The position",
        "p30" if pilot else "p0",
        "p30" if pilot else "p0",
        "hook",
        label="Position preview",
    )
    scene(
        "intro",
        "intro",
        "The position",
        "p0",
        "p0",
        "intro",
        label="Paris · 1858" if pilot else "Starting position",
    )
    branches = {line["origin"]: line for line in analysis["variations"]}
    challenges = [12, 18, 30][:challenge_count] if pilot else []
    overlays = (
        {
            3: ["f3", "e5"],
            11: ["c4", "f7"],
            17: ["g5", "f6"],
            23: ["d1", "d7"],
            33: ["g5", "d8"],
        }
        if pilot
        else {}
    )

    def branch(line, chapter, before):
        key = line["id"]
        scene(
            key + "-in",
            "variation",
            chapter,
            before,
            before,
            key + "-in",
            "branch",
            line=key,
            label="Alternative",
        )
        current = before
        for j, u in enumerate(line["moves"]):
            nextpos = f"{key}.p{j+1}"
            beat = f"{key}-{j}"
            scene(
                beat,
                "variation",
                chapter,
                current,
                nextpos,
                beat,
                "move",
                u,
                key,
                "Alternative",
            )
            current = nextpos
        scene(
            key + "-out",
            "variation",
            chapter,
            current,
            before,
            key + "-out",
            "restore",
            line=key,
            label="Return to game",
        )

    quiz = {q["index"]: q for q in education["challenges"]} if education else {}
    solutions = (
        {line["origin"]: line for line in solution_lines(education)}
        if education
        else {}
    )
    if education:
        pivot, finish = chapter_breaks(education)
    for i, p in enumerate(game["mainline"]):
        chapter = (
            (
                "The center"
                if i < 10
                else (
                    "Two targets"
                    if i < 18
                    else "The open file" if i < 30 else "The finish"
                )
            )
            if pilot
            else "The game"
        )
        before = p["before"]
        if education:
            chapter = (
                "Opening ideas"
                if i < pivot
                else "Critical decisions" if i < finish else "The finish"
            )
        if i in quiz:
            q = quiz[i]
            scene(
                f"q{i}",
                "challenge",
                chapter,
                before,
                before,
                f"q{i}",
                "challenge",
                label="Beat the Grandmaster",
                pause=q["countdown"] * 1000,
            )
            scenes[-1]["question"] = q["question"]
            branch(solutions[before], chapter, before)
        if before in branches:
            branch(branches[before], chapter, before)
        if i in challenges:
            key = f"q{i}"
            scene(
                key,
                "challenge",
                chapter,
                before,
                before,
                key,
                "challenge",
                label=f"Challenge {challenges.index(i)+1}",
                pause=6000,
            )
        key = p["id"]
        scene(
            key,
            "climax" if i >= 30 and pilot else "mainline",
            chapter,
            before,
            p["after"],
            key,
            "move",
            p["uci"],
            label=p["san"],
        )
        if education:
            moment = education["moments"][i]
            scenes[-1]["pause_ms"] = round(350 + 1100 * moment["importance"])
            visual = moment["visual"]
            phrases = speech[key]
            anchor = next(
                (j for j, txt in enumerate(phrases) if txt == visual["label"]), None
            )
            if anchor is not None:
                scenes[-1]["events"].append(
                    dict(
                        id=key + "-visual",
                        kind="diagram",
                        anchor=f"{key}.phrase_{anchor}",
                        lane="game",
                        position=p["after"],
                        move=None,
                        line=None,
                        squares=visual["squares"],
                        label=visual["label"],
                        diagram=visual,
                    )
                )
        if i + 1 in overlays:
            target = overlays[i + 1][0] if i + 1 == 33 else overlays[i + 1][1]
            anchor = next(
                (
                    f"phrase_{j}"
                    for j, text in enumerate(speech[key])
                    if j and target in text.lower()
                ),
                "explanation",
            )
            scenes[-1]["events"].append(
                dict(
                    id=key + "-arrow",
                    kind="arrow",
                    anchor=key + "." + anchor,
                    lane="game",
                    position=p["after"],
                    move=None,
                    line=None,
                    squares=overlays[i + 1],
                    label="",
                )
            )
    end = game["positions"][-1]["id"]
    if education:
        for j, card in enumerate(lesson_cards(game, education), 1):
            key = f"lesson-{j}"
            scene(
                key,
                "lessons",
                "Lessons from the game",
                end,
                end,
                key,
                label=card["concept"].replace("_", " ").title(),
                pause=800,
            )
            scenes[-1]["diagram_position"] = card["position"]
            scenes[-1]["lesson_number"] = j
    scene(
        "close",
        "lessons",
        "Lessons",
        end,
        end,
        "close",
        label="Lessons from the game",
        pause=950,
    )
    if education:
        mode = education["settings"]["evaluation_mode"]
        for sc in scenes:
            e = sc["events"][0]
            branch_id = e["line"]
            answer = bool(branch_id and branch_id.endswith("q"))
            if branch_id:
                sc["line_label"] = (
                    "Challenge solution"
                    if answer
                    else education["branch_labels"][branch_id]
                )
            if branch_id and not answer and e["kind"] == "restore":
                line = branches[sc["exit"]]
                row = analysis["rows"][int(sc["exit"][1:])]
                alternative = next(
                    c for c in row["candidates"] if c["uci"] == line["moves"][0]
                )
                sc["comparison"] = {
                    "played": row["played"]["score"],
                    "alternative": alternative["score"],
                    "depth": analysis["engine"]["depth"],
                }
            shown = (
                mode == "always"
                or (
                    mode == "after_challenge"
                    and answer
                    and e["kind"] in ("move", "restore")
                )
                or (mode == "after_variation" and not answer and e["kind"] == "restore")
                or (sc["kind"] == "lessons" and mode != "hidden")
            )
            sc["evaluation"] = (
                "shown" if shown and sc["kind"] != "challenge" else "hidden"
            )
            if (
                mode == "after_commentary"
                and e["lane"] == "game"
                and e["kind"] == "move"
            ):
                sc["evaluation"] = "on_cue"
                sc["pause_ms"] = max(sc["pause_ms"], 1250)
                sc["events"].append(
                    dict(
                        id=sc["id"] + "-eval",
                        kind="evaluation",
                        anchor=sc["beats"][0] + ".end",
                        lane="game",
                        position=sc["exit"],
                        move=None,
                        line=None,
                        squares=[],
                        label="White perspective",
                    )
                )
        rows = analysis["rows"]
        result = dict(
            kind="storyboard",
            schema_version="0.2",
            game_id=game["game_id"],
            scenes=scenes,
            history=[rows[0]["pre"]] + [r["post"] for r in rows],
            critical=[
                i + 1
                for i, r in enumerate(rows)
                if r["importance"] >= education["settings"]["critical"]
            ],
        )
        VALIDATE(result)
        return result
    return artifact("storyboard", game["game_id"], scenes=scenes)
