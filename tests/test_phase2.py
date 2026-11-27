from copy import deepcopy
from pathlib import Path
from collections import Counter
import os
import shutil

import chess
import pytest
from jsonschema.exceptions import ValidationError
from PIL import Image, ImageDraw
from beyond_the_move import chesswork
from beyond_the_move.agents import coach, story, director, commentary, review
from beyond_the_move.agents.education import coaching_plan
from beyond_the_move.broadcast import history_strip, score_label
from beyond_the_move.educational import (
    settings,
    assess,
    proves_mate,
    MODES,
    challenge_options,
)
from beyond_the_move.relationships import witnesses
from beyond_the_move.media import font
from beyond_the_move.pipeline import correct_once
from beyond_the_move.providers.local import ReferenceText
from beyond_the_move.storage import VALIDATE, read

BASE = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def edition(tmp_path_factory):
    exe = (
        os.getenv("STOCKFISH_PATH")
        or shutil.which("stockfish")
        or BASE / ".tools/stockfish/stockfish-macos-universal"
    )
    if not Path(exe).exists():
        pytest.skip("Requires installed Stockfish")
    game = chesswork.ingest((BASE / "fixtures/reti-tartakower.pgn").read_text())
    cfg = settings({})
    analysis = chesswork.analyze(
        game,
        dict(
            build="test",
            nnue="embedded",
            depth=9,
            critical_depth=10,
            multipv=3,
            threads=1,
            hash_mb=16,
        ),
        str(exe),
        tmp_path_factory.mktemp("phase2-engine"),
        2,
        cfg,
    )
    notes = coach.prepare(game, analysis)
    plan = coaching_plan(game, analysis, notes["notes"], cfg, 3, "intermediate")
    narrative = story.outline(game, notes, plan)
    script = commentary.script(game, notes, narrative, ReferenceText(), plan)
    board = director.storyboard(game, analysis, script, 3, plan)
    return game, analysis, plan, narrative, script, board


def test_importance_and_educational_outcomes(edition):
    g, a, plan, n, t, b = edition
    assert len(a["rows"]) == len(g["mainline"]) == 21
    assert all(0 < r["importance"] <= 1 and r["importance_reasons"] for r in a["rows"])
    assert a["rows"][-1]["importance"] > a["rows"][0]["importance"]
    assert "checkmate" in a["rows"][-1]["importance_reasons"]
    assert any(
        "material given in game" in r["importance_reasons"]
        or "material offered in engine line" in r["importance_reasons"]
        for r in a["rows"]
    )
    assert 3 <= len(n["cards"]) <= 5
    assert all(c["position"] in {p["id"] for p in g["positions"]} for c in n["cards"])
    assert len({s["pause_ms"] for s in b["scenes"] if s["kind"] == "mainline"}) > 1
    for artifact in (plan, n, t, b):
        VALIDATE(artifact)
    assert len(review.verify(g, a, t, b, plan)) > len(g["positions"])
    assert len(plan["challenges"]) == 3
    assert len(a["variations"]) >= 1


@pytest.mark.parametrize(
    "fen,uci,motif",
    [
        ("4k3/4n3/8/8/8/8/3R4/K7 w - - 0 1", "d2e2", "pin"),
        ("4k3/8/4q3/8/8/8/3R4/K7 w - - 0 1", "d2e2", "attack"),
        ("4q3/4k3/8/8/8/8/3R4/K7 w - - 0 1", "d2e2", "skewer"),
        ("3k3r/8/8/4N3/8/8/8/K7 w - - 0 1", "e5f7", "fork"),
        ("4k3/8/8/8/8/4B3/4R3/K7 w - - 0 1", "e3d4", "discovery"),
    ],
)
def test_motif_witnesses(fen, uci, motif):
    board = chess.Board(fen)
    facts = witnesses(board, board.parse_uci(uci))
    assert any(f["kind"] == motif and f["meaning"] == "geometric" for f in facts)
    after = board.copy()
    after.push_uci(uci)
    for f in facts:
        if f["meaning"] == "legal":
            assert after.parse_uci("".join(f["squares"])) in after.legal_moves


def test_challenge_and_graph_tampering(edition):
    g, a, p, n, t, b = edition
    for field in ("line", "answers"):
        bad = deepcopy(p)
        bad["challenges"][0][field] = ["a1a8"]
        with pytest.raises(ValueError):
            review.verify(g, a, t, b, bad)
    bad = deepcopy(b)
    bad["history"].reverse()
    with pytest.raises(ValueError):
        review.verify(g, a, t, bad, p)
    bad = deepcopy(b)
    event = next(
        e for s in bad["scenes"] for e in s["events"] if e["kind"] == "diagram"
    )
    event["squares"] = ["a1", "h8"]
    with pytest.raises(ValueError):
        review.verify(g, a, t, bad, p)
    event["diagram"]["meaning"] = "guaranteed safe"
    with pytest.raises(ValidationError):
        VALIDATE(bad)


@pytest.mark.parametrize("mode", MODES)
def test_eval_modes(edition, mode):
    g, a, p, n, t, b = edition
    p = deepcopy(p)
    p["settings"]["evaluation_mode"] = mode
    scenes = director.storyboard(g, a, t, 3, p)["scenes"]
    assert all(s["evaluation"] == "hidden" for s in scenes if s["kind"] == "challenge")
    shown = [s for s in scenes if s["evaluation"] == "shown" and s["kind"] != "lessons"]
    if mode == "hidden":
        assert all(s["evaluation"] == "hidden" for s in scenes)
    if mode == "always":
        assert all(
            s["evaluation"] == "shown" for s in scenes if s["kind"] == "mainline"
        )
    if mode == "after_variation":
        assert shown and all(s["events"][0]["kind"] == "restore" for s in shown)
    if mode == "after_challenge":
        assert shown and all(s["events"][0]["line"].endswith("q") for s in shown)
    if mode == "after_commentary":
        assert all(
            any(e["anchor"].endswith(".end") for e in s["events"])
            for s in scenes
            if s["kind"] == "mainline"
        )


def test_graph_future_is_invisible():
    a = [{"cp_white": 0}, {"cp_white": 100}, {"mate_for": "black", "moves": 2}]

    def pixels(history):
        image = Image.new("RGB", (1920, 1080))
        history_strip(ImageDraw.Draw(image), history, [1, 2], 1, 1, font)
        return image.tobytes()

    assert pixels(a) == pixels(a[:2] + [{"terminal": "draw"}])
    assert "Black" in score_label(a[-1])


def test_short_mate_proof_and_thresholds(edition):
    g, a, p, n, t, b = edition
    after = chess.Board(g["positions"][-1]["fen"])
    assert proves_mate(after.fen(), chess.WHITE, 0)
    assert not proves_mate(chess.STARTING_FEN, chess.WHITE, 1)
    ply = g["mainline"][0]
    row = deepcopy(a["rows"][0])
    row["loss_cp"] = 110
    assess(chess.Board(), ply, row, settings({"swing_cp": 100}))
    assert "evaluation swing" in row["importance_reasons"]
    assess(chess.Board(), ply, row, settings({"swing_cp": 2000}))
    assert "evaluation swing" not in row["importance_reasons"]
    with pytest.raises(ValueError):
        settings({"countdown": -1})


def test_correction_route_and_ceiling(tmp_path):
    path = tmp_path / "corrections.json"

    def verify(v):
        if v != "verified":
            raise review.ScriptError("unsupported fact")

    assert (
        correct_once(
            lambda: "draft", verify, path, "commentary", repair=lambda _: "verified"
        )
        == "verified"
    )
    assert read(path)[0]["responsible"] == "commentary"
    with pytest.raises(review.ScriptError):
        correct_once(lambda: "bad", verify, path, "director")
    assert [r["attempt"] for r in read(path)[1:]] == [1, 2]


@pytest.mark.parametrize(
    "kind", ["best", "predict", "defense", "threat", "tactic", "mate"]
)
def test_challenge_selection_contract(kind):
    # Isolate the selection policy using one root and a controlled search result.
    cases = {
        "threat": ("4r2k/8/8/8/8/8/8/4K3 w - - 0 1", "e1d1"),
        "mate": ("7k/8/5KQ1/8/8/8/8/8 w - - 0 1", "g6g7"),
        "tactic": ("3k3r/8/8/4N3/8/8/8/K7 w - - 0 1", "e5f7"),
    }
    fen, uci = cases.get(kind, (chess.STARTING_FEN, "e2e4"))
    board = chess.Board(fen)
    other = next(m.uci() for m in board.legal_moves if m.uci() != uci)
    score = {"mate_for": "white", "moves": 1} if kind == "mate" else {"cp_white": 280}
    evidence = {"defense": ["defensive resource"], "tactic": ["tactical pattern"]}.get(
        kind, []
    )
    row = dict(
        played=dict(score=score, pv=[uci]),
        best=other if kind in ("threat", "predict") else uci,
        pre=score,
        candidates=[
            dict(uci=uci, score=score),
            dict(uci=other, score={"cp_white": 265}),
        ],
        importance=0.7,
        importance_reasons=evidence,
    )
    game = dict(
        positions=[dict(fen=fen)], mainline=[dict(side="white", uci=uci, before="p0")]
    )
    quiz = challenge_options(game, dict(rows=[row]), settings({}), 1)[0]
    assert quiz["type"] == kind and quiz["line"] == [uci]
    if kind == "threat":
        assert quiz["checking_squares"] == ["e8"]
        assert set(quiz["answers"]) == {m.uci() for m in board.legal_moves}
    elif kind == "best":
        assert set(quiz["answers"]) == {uci, other}
    else:
        assert quiz["answers"] == [uci]
    if kind == "mate":
        board.push_uci(uci)
        assert board.is_checkmate()


def test_pin_is_geometric_only():
    board = chess.Board("4k3/4n3/8/5P2/8/8/3R4/K7 w - - 0 1")
    facts = witnesses(board, board.parse_uci("d2e2"))
    board.push_uci("d2e2")
    assert board.is_attacked_by(chess.BLACK, chess.F5)
    assert chess.Move.from_uci("e7f5") not in board.legal_moves
    assert any(f["kind"] == "pin" for f in facts)
    assert not any(
        f["meaning"] == "legal" and f["squares"] == ["e7", "f5"] for f in facts
    )


def test_mislabeled_reveal_is_rejected(edition):
    game, analysis, plan, narrative, script, board = edition
    wrong = deepcopy(board)
    next(sc for sc in wrong["scenes"] if "comparison" in sc)["comparison"]["played"] = {
        "cp_white": 101010
    }
    with pytest.raises(ValueError, match="variation comparison"):
        review.verify(game, analysis, script, wrong, plan)
    wrong = deepcopy(board)
    next(sc for sc in wrong["scenes"] if sc["kind"] == "challenge")["pause_ms"] += 1
    with pytest.raises(ValueError, match="countdown"):
        review.verify(game, analysis, script, wrong, plan)
