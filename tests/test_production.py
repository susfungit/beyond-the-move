import os
import shutil
import struct
import wave
from copy import deepcopy
from pathlib import Path
from decimal import Decimal

import pytest
from beyond_the_move import audio, chesswork
from beyond_the_move.agents import coach, story, commentary, director, review, prompt
from beyond_the_move.providers.cloud import Budget, Gemini, Neural2
from beyond_the_move.providers.local import ReferenceText
from beyond_the_move.storage import ROOT, read, save

BASE = Path(__file__).resolve().parents[1]
ENGINE = (
    os.environ.get("STOCKFISH_PATH")
    or shutil.which("stockfish")
    or BASE / ".tools/stockfish/stockfish-macos-universal"
)


@pytest.fixture(scope="module")
def bundle(tmp_path_factory):
    if not Path(ENGINE).is_file():
        pytest.skip("Stockfish integration needs STOCKFISH_PATH")
    g = chesswork.ingest((BASE / "fixtures/opera.pgn").read_text())
    spec = dict(
        build="test",
        nnue="embedded",
        depth=5,
        critical_depth=6,
        multipv=3,
        threads=1,
        hash_mb=16,
    )
    a = chesswork.analyze(g, spec, str(ENGINE), tmp_path_factory.mktemp("engine"), 2)
    c = coach.prepare(g, a)
    n = story.outline(g, c)
    t = commentary.script(g, c, n, ReferenceText())
    b = director.storyboard(g, a, t)
    return g, a, c, n, t, b


def test_coach(bundle):
    assert len(bundle[2]["notes"]) == 33 and len(bundle[2]["variations"]) == 2


def test_story(bundle):
    assert len(bundle[3]["lessons"]) == 3 and len(bundle[3]["turning_points"]) == 3


def test_commentary(bundle):
    g, a, c, n, t, b = bundle
    assert len([beat for beat in t["beats"] if beat["covered_plies"]]) == 33

    class Broken:
        def generate(self, *args):
            return {}

    with pytest.raises(ValueError):
        commentary.script(g, c, n, Broken())


def test_director(bundle):
    scenes = bundle[-1]["scenes"]
    assert [s["entry"] for s in scenes if s["kind"] == "challenge"] == [
        "p12",
        "p18",
        "p30",
    ]
    assert sum(s["events"][0]["kind"] == "restore" for s in scenes) == 2


def test_review(bundle):
    g, a, c, n, t, b = bundle
    assert len(review.verify(g, a, t, b)) >= 34
    bad = deepcopy(b)
    next(s for s in bad["scenes"] if s["events"][0]["kind"] == "restore")["exit"] = "p0"
    with pytest.raises(ValueError):
        review.verify(g, a, t, bad)
    bad = deepcopy(t)
    bad["beats"][1]["claims"][0]["evidence"] = ["made-up"]
    with pytest.raises(ValueError):
        review.verify(g, a, bad, b)


def test_budget_across_instances(tmp_path):
    path = tmp_path / "ledger.json"
    first = Budget(path, 1)
    receipt = first.reserve("test", Decimal(".7"))
    with pytest.raises(ValueError):
        Budget(path, 1).reserve("test", Decimal(".31"))
    first.settle(receipt, Decimal(".25"), characters=10)
    Budget(path, 1).reserve("test", Decimal(".75"))
    with pytest.raises(ValueError):
        first.reserve("test", Decimal(".000001"))


def test_gemini_contract(monkeypatch, tmp_path):
    ledger = Budget(tmp_path / "ledger.json", 1)
    monkeypatch.setenv("GEMINI_API_KEY", "fixture")

    def post(url, payload, headers):
        assert headers["x-goog-api-key"] == "fixture"
        return {
            "usageMetadata": {"promptTokenCount": 60, "totalTokenCount": 95},
            "candidates": [
                {"content": {"parts": [{"text": '{"m1":"White claims the center."}'}]}}
            ],
        }

    monkeypatch.setattr("beyond_the_move.providers.cloud.post", post)
    assert Gemini(ledger).generate("Test", {"m1": "text"})["m1"].startswith("White")
    assert read(ledger.path)[0]["output_tokens"] == 35
    with pytest.raises(ValueError):
        Neural2(ledger, "unknown-tier")


class SpeechFixture:
    def speak(self, text, path):
        with wave.open(str(path), "wb") as w:
            w.setparams((1, 2, 48000, 0, "NONE", "fixture"))
            w.writeframes(struct.pack("<hh", 100, -100) * 2400)


def test_timing(bundle, tmp_path):
    g, a, c, n, t, b = bundle
    out = audio.synthesize(
        tmp_path, tmp_path / "cache", t, b, SpeechFixture(), ["fixture"], {}
    )
    tl = audio.timeline(tmp_path, b, out, 30)
    with wave.open(str(tmp_path / "audio/mixed_audio.wav")) as w:
        assert w.getnframes() == tl["total_frames"] * 1600
    assert all(c["end_sample"] > c["start_sample"] for c in tl["cues"])
    assert "00:00:00,000" in (tmp_path / "output/subtitles.srt").read_text()
    for q in [s for s in tl["scenes"] if s["id"].startswith("q")]:
        assert q["end_frame"] - q["start_frame"] >= 180


def test_prompt_interfaces():
    assert (
        len(
            {
                prompt(k)
                for k in (
                    "coach",
                    "story",
                    "director",
                    "commentary",
                    "review",
                    "orchestrator",
                )
            }
        )
        == 6
    )
