from copy import deepcopy
from pathlib import Path

import chess
import chess.engine
import pytest
from beyond_the_move.chesswork import ingest, score, spoken_move
from beyond_the_move.media import center, transition

FIX = Path(__file__).resolve().parents[1] / "fixtures"


def test_opera():
    g = ingest((FIX / "opera.pgn").read_text())
    assert (
        len(g["mainline"]) == 33
        and chess.Board(g["positions"][-1]["fen"]).is_checkmate()
    )
    assert g["mainline"][22]["san"] == "O-O-O"


@pytest.mark.parametrize(
    "text",
    [
        ' [Result "1-0"]\n\n1. e4 0-1'.lstrip(),
        "1. e4 1-0 e5",
        "1. e4 ) *",
        "1. e4 INVALID e5 *",
        "1. e4 e5 2. Bh6 *",
        "1. e4 (1. Qh5) *",
        "",
        "1. f3 e5 2. g4 Qh4# 1-0",
    ],
)
def test_invalid(text):
    with pytest.raises(ValueError):
        ingest(text)


def test_notes_clocks_custom_start():
    s = '[SetUp "1"]\n[FEN "4k3/8/8/8/8/8/8/4K2R b - - 0 17"]\n\n17... Kd7 {[%clk 0:02:00]} (17... Kf7) 18. Rh7+ *'
    g = ingest(s)
    assert g["mainline"][0]["side"] == "black" and g["mainline"][0]["fullmove"] == 17
    assert g["mainline"][0]["clock_seconds"] == 120


def test_perspective():
    assert score(chess.engine.PovScore(chess.engine.Cp(54), chess.BLACK)) == {
        "cp_white": -54
    }
    assert score(chess.engine.PovScore(chess.engine.Mate(3), chess.BLACK)) == {
        "mate_for": "black",
        "moves": 3,
    }


@pytest.mark.parametrize(
    "fen,uci",
    [
        ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "e1g1"),
        ("r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1", "e8c8"),
        ("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1", "e5d6"),
        ("4k3/P7/8/8/8/8/8/4K3 w - - 0 1", "a7a8n"),
    ],
)
def test_special_animation(fen, uci):
    board = chess.Board(fen)
    m = board.parse_uci(uci)
    expected = board.copy()
    expected.push(m)
    end = transition(board, m, 1)
    assert set(end) == {
        (piece, center(sq)) for sq, piece in expected.piece_map().items()
    }
    assert transition(board, m, 0.5) != end
    if m.promotion:
        assert "knight" in spoken_move(board, m)
