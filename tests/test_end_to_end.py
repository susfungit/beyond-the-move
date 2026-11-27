import math
import os
import shutil
import struct
import wave
from pathlib import Path

import pytest
from beyond_the_move.pipeline import ProductionOrchestrator
from beyond_the_move.providers.local import SystemSpeech
from beyond_the_move.storage import ROOT, read

BASE = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("edition", [1, 2, 3])
def test_real_engine_and_mp4_with_mock_speech(tmp_path, monkeypatch, edition):
    engine = (
        os.getenv("STOCKFISH_PATH")
        or shutil.which("stockfish")
        or BASE / ".tools/stockfish/stockfish-macos-universal"
    )
    if not Path(engine).is_file():
        pytest.skip("Set STOCKFISH_PATH to run this integration")
    calls = []

    def speak(self, text, path):
        calls.append(text)
        with wave.open(str(path), "wb") as audio:
            audio.setparams((1, 2, 48000, 0, "NONE", "fixture"))
            samples = [
                round(7000 * math.sin(i * 2 * math.pi * 440 / 48000))
                for i in range(16000)
            ]
            audio.writeframes(struct.pack("<16000h", *samples))

    monkeypatch.setattr(SystemSpeech, "speak", speak)
    config = dict(
        read(ROOT / "presets/opera.json"),
        stockfish=str(engine),
        engine_name="test",
        voice="fixture",
        tts="local",
        llm="reference",
        max_usd=0,
        depth=5,
        critical_depth=6,
        fps=12,
        variation_count=1,
        challenge_count=min(1, edition - 1),
        edition=edition,
        education={"countdown": 1},
    )
    producer = ProductionOrchestrator(
        tmp_path / "production", tmp_path / "cache", config
    )
    text = (BASE / "fixtures/second.pgn").read_text()
    run = producer.produce(text)
    assert (run / "output/final_video.mp4").stat().st_size > 5000
    report = read(run / "output/production_report.json")
    assert report["coverage"] == 1 and report["status"] == "awaiting_review"
    assert report["estimated_usd"] == 0
    receipts = read(run / "manifest.json")
    calls.clear()
    assert producer.produce(text) == run
    assert not calls and read(run / "manifest.json")["render"] == receipts["render"]
    producer.rerun = "timeline"
    producer.produce(text)
    assert not calls and read(run / "manifest.json")["render"] == receipts["render"]
