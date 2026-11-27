import base64
import io
import wave
from pathlib import Path

import chess
import pytest

from beyond_the_move.positions import inspect
from beyond_the_move.providers.cloud import Budget, Neural2
from beyond_the_move.providers.local import ArchivedText
from beyond_the_move.storage import read


def test_geometric_pin_and_legal_capture():
    board = chess.Board("4k3/4n3/8/8/8/8/4R3/K7 b - - 0 1")
    data = inspect(board.fen())
    assert "e7" in data["pinned_to_king"]
    assert "d5" in data["geometric_attacks"]["e7"]
    assert not any(m.startswith("e7") for m in data["legal_captures_for_side_to_move"])


def test_neural2_contract(tmp_path, monkeypatch):
    auth = pytest.importorskip("google.auth")

    class Credentials:
        def before_request(self, request, method, url, headers):
            headers["authorization"] = "Bearer fixture"

    monkeypatch.setattr(
        auth, "default", lambda **kw: (Credentials(), "fixture-project")
    )
    memory = io.BytesIO()
    with wave.open(memory, "wb") as f:
        f.setparams((1, 2, 48000, 0, "NONE", "fixture"))
        f.writeframes(bytes(960))

    def post(url, payload, headers):
        assert payload["voice"]["name"] == "en-US-Neural2-F"
        assert headers["authorization"] == "Bearer fixture"
        return {"audioContent": base64.b64encode(memory.getvalue()).decode()}

    monkeypatch.setattr("beyond_the_move.providers.cloud.post", post)
    ledger = Budget(tmp_path / "ledger.json", 1)
    path = tmp_path / "clip.wav"
    Neural2(ledger, "en-US-Neural2-F").speak("Knight takes.", path)
    assert read(ledger.path)[0]["characters"] == 13
    with wave.open(str(path)) as f:
        assert f.getframerate() == 48000


def test_archive_rejects_other_game():
    root = Path(__file__).resolve().parents[1]
    with pytest.raises(ValueError):
        ArchivedText(root / "fixtures/opera-gemini-draft.json").generate(
            "test", {"m1": "different game"}
        )
