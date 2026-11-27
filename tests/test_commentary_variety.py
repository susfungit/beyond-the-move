from beyond_the_move.agents import coach, commentary, story
from beyond_the_move.chesswork import ingest


def position_notes(text):
    game = ingest(text)
    rows = [
        dict(facts=[p["id"]], candidates=[], importance=0.1) for p in game["mainline"]
    ]
    result = coach.prepare(game, dict(rows=rows, variations=[]))
    return game, result


def test_exchange_and_recap_offer_different_information():
    game, analysis = position_notes(
        "1. e4 e5 2. Nf3 Nc6 3. Bb5 Nf6 4. O-O Nxe4 5. d4 Be7 6. Qe2 Nd6 7. Bxc6 bxc6 *"
    )
    notes = analysis["notes"]
    assert notes["m14"]["idea"] == "doubled pawns"
    assert "c6 and one on c7" in notes["m14"]["explanation"]
    phrases = [
        s.strip() for n in notes.values() for s in coach.sentences(n["explanation"])
    ]
    assert len(phrases) == len(set(phrases))
    recap = story.outline(game, analysis)
    assert len(set(l["text"] for l in recap["lessons"])) == 3
    assert all(
        l["text"] not in [n["explanation"] for n in notes.values()]
        for l in recap["lessons"]
    )


def test_repetition_refers_to_the_actual_earlier_position():
    game, analysis = position_notes("1. Nf3 Nf6 2. Ng1 Ng8 *")
    assert analysis["notes"]["m4"]["idea"] == "repetition"
    assert "start of the game" in analysis["notes"]["m4"]["explanation"]


def test_provider_boilerplate_falls_back_to_evidence():
    class Repetitive:
        def generate(self, instructions, notes):
            return {
                k: v + " Compare its reach before the opponent replies."
                for k, v in notes.items()
            }

    game, notes = position_notes("1. d4 d5 2. Nf3 Nf6 *")
    out = commentary.script(game, notes, story.outline(game, notes), Repetitive())
    moves = [b for b in out["beats"] if b["covered_plies"]]
    assert len(moves) == 4
    for b in moves:
        assert b["spoken"].endswith(notes["notes"][b["id"]]["explanation"])
