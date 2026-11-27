from ..chesswork import opera
from ..storage import artifact
from . import prompt


def outline(game, coach, education=None):
    prompt("story")
    order = sorted(coach["notes"], key=lambda m: -coach["notes"][m]["importance"])
    if education:
        from .education import lesson_cards

        cards = lesson_cards(game, education)
        lessons = [(card["guidance"], card["ply"]) for card in cards]
        theme = " and ".join(
            card["concept"].replace("_", " ") for card in cards[:2]
        ).capitalize()
    elif opera(game):
        theme = "Development, initiative and the unprepared king"
        lessons = [
            ("Develop a piece with a threat when you can.", "m3"),
            ("When you castle, look for the file your rook gains.", "m23"),
            (
                "Before giving up material, calculate where the defender has to go.",
                "m31",
            ),
        ]
    else:
        theme = "How each move changes the position"
        takeaways = {
            "repetition": "When the pieces return to familiar squares, check whose turn it is and whether the whole position has repeated.",
            "mate": "Before calling a check decisive, look for a king move, a capture and an interposition.",
            "stalemate": "Leave the opposing king a legal move when you still need to convert an advantage.",
            "forced reply": "When checking, count the legal replies before calculating the next move.",
            "king escapes": "Count escape squares to see how much a check actually achieves.",
            "king approach": "In the endgame, measure the king’s route to the pawn one diagonal step at a time.",
            "queen trade": "Before exchanging queens, decide which remaining pieces will do the work.",
            "opened line": "When you push a pawn, look behind it for a newly opened line.",
            "doubled pawns": "A recapture can restore material while changing which pawns can defend one another.",
            "passed pawn": "Find the enemy pawns that could stop an advance before assigning a piece to blockade it.",
            "recapture": "Calculate through the recapture and look at which piece ends up on the contested square.",
            "pin": "Trace the line beyond a pinned piece before counting it as a defender.",
            "double attack": "Check for a second target whenever a piece moves with tempo.",
            "open file": "Look for an entry square when your rook gets an open file.",
            "castling": "When choosing to castle, consider the new square for the rook as well as the king.",
            "support": "When a defender joins the fight, count the attacks and defenses on that square again.",
            "development": "Give a developing piece a concrete job on its first move.",
            "attack": "After an attack, look for the target’s resources before assuming it must retreat.",
            "center": "Look at which central squares a move controls as well as which one it occupies.",
        }
        lessons = []
        for m in order:
            takeaway = takeaways.get(coach["notes"][m]["idea"])
            if takeaway and all(text != takeaway for text, _ in lessons):
                lessons.append((takeaway, m))
            if len(lessons) == 3:
                break
        if not lessons:
            lessons = [
                (
                    "Compare the position before and after the decision that gave you the most trouble.",
                    order[0],
                )
            ]
    result = artifact(
        "narrative",
        game["game_id"],
        theme=theme,
        chapter_order=["The position", "The game", "Lessons"],
        turning_points=order[:3],
        lessons=[
            dict(
                id=f"lesson{i}",
                kind="teaching",
                text=t,
                evidence=coach["notes"][m]["evidence"],
            )
            for i, (t, m) in enumerate(lessons)
        ],
    )

    if education:
        from ..storage import VALIDATE

        result.update(
            schema_version="0.2",
            cards=cards,
            chapter_order=[
                "The position",
                "Opening ideas",
                "Critical decisions",
                "The finish",
                "Lessons from the game",
                "Lessons",
            ],
        )
        VALIDATE(result)
    return result
