from copy import deepcopy
from pathlib import Path
import time
import chess
import pytest
from jsonschema import ValidationError
from beyond_the_move import chesswork, signature, signature_review, signature_scenes
from beyond_the_move.agent_tools import Tools, LimitReached
from beyond_the_move.agents import coach, commentary, director, review, story
from beyond_the_move.agents.education import coaching_plan
from beyond_the_move.agents.investigators import investigate, collaborate
from beyond_the_move.educational import settings as education_settings
from beyond_the_move.providers.local import ReferenceText
from beyond_the_move.storage import VALIDATE
from beyond_the_move.strategy import diagram, replay, KINDS
from beyond_the_move.signature_media import frame
import os, shutil

BASE = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def production(tmp_path_factory):
    exe = (
        os.getenv("STOCKFISH_PATH")
        or shutil.which("stockfish")
        or BASE / ".tools/stockfish/stockfish-macos-universal"
    )
    if not Path(exe).is_file():
        pytest.skip("Requires Stockfish")
    cache = tmp_path_factory.mktemp("sf3")
    text = (BASE / "fixtures/opera.pgn").read_text()
    g = chesswork.ingest(text)
    opts = education_settings({})
    cfg = signature.settings({"depth": 9, "seconds": 20, "engine_calls": 4})
    a = chesswork.analyze(
        g,
        dict(
            depth=8,
            critical_depth=9,
            multipv=3,
            hash_mb=16,
            threads=1,
            build="test",
            nnue="embedded",
        ),
        str(exe),
        cache,
        3,
        opts,
    )
    c = coach.prepare(g, a, use_archive=False)
    e = coaching_plan(g, a, c["notes"], opts, 3, "intermediate")
    n = story.outline(g, c, e)
    p = signature.build(g, a, e, cfg, text, cache, str(exe))
    signature_review.validate(g, a, p)
    s = signature_scenes.enrich_script(
        commentary.script(g, c, n, ReferenceText(), e), g, p, e
    )
    b = signature_scenes.direct(director.storyboard(g, a, s, 3, e), g, p, e)
    return g, a, e, p, s, b, cfg, cache, str(exe)


def test_full_cut_and_finite_evidence(production):
    g, a, e, p, s, b, cfg, cache, exe = production
    assert len(p["parallel"]) == 2 and len(p["discussions"]) == 2
    assert p["investigations"] and p["maps"]
    signature_review.validate_cut(g, p, s, b)
    pos = review.verify(g, a, s, b, e)
    for c in p["parallel"]:
        origin = chess.Board(pos[c["origin"]])
        before = origin.fen()
        assert replay(origin, c["actual"]).fen() == c["endpoints"]["actual"]
        assert replay(origin, c["alternative"]).fen() == c["endpoints"]["alternative"]
        assert before == origin.fen()
    for sc in b["scenes"]:
        if "signature" in sc:
            assert sc["entry"] == sc["exit"]
    assert (
        p["usage"]["engine_calls"] <= cfg["engine_calls"]
        and p["usage"]["reserved_tokens"] == 0
    )
    assert {f["role"] for d in p["discussions"] for f in d["findings"]} == {
        "alex",
        "sam",
    }


@pytest.mark.parametrize(
    "path",
    [
        "actual",
        "alternative",
        "actual_score",
        "endpoint",
        "line",
        "claim",
        "map",
        "history",
        "discuss",
        "restore",
        "speaker",
        "time",
    ],
)
def test_rejects_tampered_evidence(production, path):
    g, a, e, p, s, b, *_ = production
    p, s, b = deepcopy((p, s, b))
    comp = p["parallel"][0]
    if path in ("actual", "alternative"):
        comp[path] = ["a1a8"]
    if path == "actual_score":
        comp[path] = {"cp_white": 9999}
    if path == "endpoint":
        comp["endpoints"]["actual"] = chess.STARTING_FEN
    if path == "line":
        p["discussions"][0]["findings"][0]["line"] = ["a1a8"]
    if path == "claim":
        p["discussions"][0]["findings"][0]["observation"] = "Guaranteed win."
    if path == "map":
        p["maps"][0]["diagram"]["squares"].append("a1")
    if path == "history":
        p["investigations"][0]["examined"] = []
    if path == "discuss":
        p["discussions"][0]["dialogue"][0]["text"] = "Mate in four."
    if path in ("restore", "speaker", "time"):
        sc = next(s for s in b["scenes"] if s["kind"] == "discussion")
        if path == "restore":
            sc["exit"] = "p0"
        if path == "speaker":
            sc["signature"]["shots"][0]["speaker"] = "sam"
        if path == "time":
            sc["events"][0]["anchor"] = "unheard.start"
    with pytest.raises((ValueError, ValidationError)):
        signature_review.validate(g, a, p)
        signature_review.validate_cut(g, p, s, b)


def test_feature_switches_and_termination(production):
    g, a, e, p, s, b, cfg, cache, exe = production
    disabled = signature.settings(
        dict(
            parallel=False,
            dual=False,
            detective=False,
            strategic=False,
            explorer=False,
            cinematic=False,
            sound=False,
        )
    )
    plan = signature.build(
        g, a, e, disabled, (BASE / "fixtures/opera.pgn").read_text(), cache, exe
    )
    assert not any(
        plan[k]
        for k in (
            "parallel",
            "discussions",
            "investigations",
            "maps",
            "explorations",
            "tools",
        )
    )
    limited = signature.build(
        g,
        a,
        e,
        signature.settings({"tool_calls": 0}),
        (BASE / "fixtures/opera.pgn").read_text(),
        cache,
        exe,
    )
    assert (
        not limited["tools"]
        and not limited["discussions"]
        and any("limit" in t["termination"] for t in limited["runs"])
    )
    empty_questions = coaching_plan(
        g,
        a,
        coach.prepare(g, a)["notes"],
        education_settings({}),
        3,
        "intermediate",
        [],
    )
    assert not empty_questions["challenges"]


def test_agent_tool_permissions_deadlines_and_cache(production):
    g, a, e, p, s, b, cfg, cache, exe = production
    tools = Tools(g, a, cfg, cache, exe)
    ref = p["discussions"][0]["origin"]
    i = int(ref[1:])
    u = a["rows"][i]["best"]
    v = tools.call("alex", "analyze_candidate_move", ref, uci=u, depth=5)
    assert v["value"]["uci"] == u and tools.history[-1]["cache"] == "main analysis"
    with pytest.raises(LimitReached):
        tools.call("sam", "analyze_candidate_move", ref, uci=u, depth=40)
    with pytest.raises(ValueError):
        tools.call("director", "analyze_candidate_move", ref, uci=u)
    with pytest.raises(ValueError):
        tools.call("sam", "get_position", "p999")
    with pytest.raises(ValueError):
        tools.call("alex", "validate_variation", ref, moves=["0000"])
    assert tools.history[-1]["status"] == "error"
    tools.deadline = time.monotonic() - 1
    with pytest.raises(LimitReached):
        tools.call("detective", "get_position", ref)
    tools = Tools(g, a, dict(cfg, engine_calls=0, depth=23), cache, exe)
    with pytest.raises(LimitReached):
        tools.call("sam", "analyze_candidate_move", ref, uci=u, depth=23)


@pytest.mark.parametrize("kind", KINDS)
def test_strategic_tools_do_not_mutate_position(kind):
    b = chess.Board()
    moves = ["e2e4", "e7e5"]
    d = diagram(b, kind, moves)
    assert b.fen() == chess.STARTING_FEN
    assert all(s in chess.SQUARE_NAMES for s in d["squares"])
    assert all(
        a in chess.SQUARE_NAMES and z in chess.SQUARE_NAMES for a, z in d["links"]
    )
    assert d["meaning"] in (
        "material and geometry",
        "geometric",
        "position change",
        "legal sequence",
        "legal",
    )
    if kind == "mobility":
        assert d["meaning"] == "legal"
    if kind == "route":
        assert d["links"] == [["e2", "e4"], ["e7", "e5"]]


def test_sequential_shots_and_enlargement(production):
    g, a, e, p, *_ = production
    p = deepcopy(p)
    p["settings"]["focus"] = "actual"
    p["parallel"][0]["mode"] = "sequential"
    seq = signature_scenes.blocks(g, p)[0]
    shots = [turn["shot"] for turn in seq["turns"]]
    assert all(not (sh["left"]["move"] and sh["right"]["move"]) for sh in shots)
    assert shots[-2]["focus"] == "actual" and shots[-1]["focus"] == "restore"
    assert shots[-1]["left"]["path"] == shots[-1]["right"]["path"] == []


def test_supplied_notes_and_investigator_context(production):
    text = '[Event "Annotated"]\n[Annotator "Game editor"]\n\n1. e4 {The pawn takes central space.} (1. d4 d5) e5 *'
    notes = signature.source_notes(text)
    assert notes["p0"]["lines"] == [["d2d4", "d7d5"]]
    assert notes["p1"]["annotator"] == "Game editor"
    g, a, e, p, s, b, cfg, cache, exe = production

    class Selector:
        choice_input_tokens = 0
        choice_output_tokens = 0

        def __init__(self):
            self.contexts = []

        def choice_bound(self, instructions, packet):
            return 100

        def choose(self, instructions, packet, timeout):
            self.contexts.append(packet)
            return "z9z8"

    selector = Selector()
    cfg = dict(cfg, agent_backend="provider", tokens=200, max_discussions=1)
    result = signature.build(
        g, a, e, cfg, (BASE / "fixtures/opera.pgn").read_text(), cache, exe, selector
    )
    assert len(result["corrections"]) == 2 and result["usage"]["reserved_tokens"] == 200
    assert len(selector.contexts) == 2 and all(
        len(c["position"]["recent"]) <= 4 for c in selector.contexts
    )
    assert all("game" not in c and len(c["choices"]) <= 3 for c in selector.contexts)
    signature_review.validate(g, a, result)


def test_one_round_and_hidden_evaluation(production):
    g, a, e, p, s, b, cfg, cache, exe = production
    tools = Tools(g, a, cfg, cache, exe)
    d = collaborate(tools, p["discussions"][0]["origin"], dict(cfg, rounds=1))
    assert d["rounds"] == 1 and not d["reviews"]
    e = deepcopy(e)
    e["settings"]["evaluation_mode"] = "hidden"
    cut = signature_scenes.direct(director.storyboard(g, a, s, 3, e), g, p, e)
    assert all(sc["evaluation"] == "hidden" for sc in cut["scenes"])


@pytest.mark.parametrize(
    "values",
    [
        {"tool_calls": -1},
        {"depth": True},
        {"mode": "fast"},
        {"dual": "yes"},
        {"voices": {"alex": "same", "sam": "same"}},
        {"map_kinds": ["unsafe"]},
    ],
)
def test_bad_configuration(values):
    with pytest.raises(ValueError):
        signature.settings(values)


def test_two_voices_and_measured_subtitles(tmp_path):
    import wave
    import struct
    from beyond_the_move import audio
    from beyond_the_move.storage import read

    class Voice:
        def __init__(self, sample):
            self.sample = sample
            self.calls = 0

        def speak(self, text, path):
            self.calls += 1
            with wave.open(str(path), "wb") as f:
                f.setparams((1, 2, 48000, 0, "NONE", "fixture"))
                f.writeframes(struct.pack("<h", self.sample) * 4800)

    alex, sam = Voice(2000), Voice(-2000)
    speakers = {
        k: (v, [{"model": k.title()}]) for k, v in [("alex", alex), ("sam", sam)]
    }
    script = dict(
        game_id="voice-test",
        beats=[dict(id=k, spoken="Same sentence.", speaker=k) for k in speakers],
    )
    scene = dict(
        id="pair",
        kind="discussion",
        beats=list(speakers),
        pause_ms=250,
        chapter="Discussion",
        events=[dict(id=k, anchor=k + ".start", move=None) for k in speakers],
    )
    board = dict(schema_version="0.3", scenes=[scene])

    def synth():
        return audio.synthesize(
            tmp_path,
            tmp_path / "cache",
            script,
            board,
            alex,
            [{"model": "Narrator"}],
            {},
            speakers,
        )

    record = synth()
    assert [c["voice"] for c in record["clips"]] == ["Alex", "Sam"]
    assert [c["speaker"] for c in record["clips"]] == ["alex", "sam"]
    assert synth() == record and (alex.calls, sam.calls) == (1, 1)
    assert len({audio.pcm(tmp_path / c["path"]) for c in record["clips"]}) == 2
    tl = audio.timeline(tmp_path, board, record, 24)
    assert [c["text"].split(" · ")[0] for c in tl["cues"]] == ["Alex", "Sam"]
    assert tl["cues"][1]["start_sample"] == tl["events"][1]["frame"] * 2000
    assert tl["cues"][0]["end_sample"] < tl["cues"][1]["start_sample"]
    speakers.pop("sam")
    with pytest.raises(ValueError, match="Missing voice"):
        synth()


def test_deeper_search_cache_and_failure_trace(production, tmp_path, monkeypatch):
    g, a, e, p, s, b, cfg, _, exe = production
    ref = p["discussions"][0]["origin"]
    u = a["rows"][int(ref[1:])]["best"]
    cfg = dict(cfg, depth=12)
    tools = Tools(g, a, cfg, tmp_path / "first", exe)

    def query(t):
        return t.call("sam", "analyze_candidate_move", ref, uci=u, depth=12)["value"]

    first = query(tools)
    again = Tools(g, a, cfg, tmp_path / "first", exe)
    assert (
        query(again) == first
        and again.history[-1]["cache"] == "disk"
        and not again.searches
    )

    def timeout(*args, **kwargs):
        raise TimeoutError("Engine startup expired")

    monkeypatch.setattr(chess.engine.SimpleEngine, "popen_uci", timeout)
    broken = Tools(g, a, cfg, tmp_path / "second", exe)
    with pytest.raises(TimeoutError):
        query(broken)
    assert broken.history[-1]["status"] == "limited"


def test_unsupported_peer_verdict(production):
    g, a, _, p, *_ = production
    bad = deepcopy(p)
    bad["discussions"][0]["verdict"] = "Peer search prefers a1a8 at depth 99."
    with pytest.raises(ValueError, match="peer verdict"):
        signature_review.validate(g, a, bad)


def test_annotated_comparison_with_requested_root_search(production):
    import io
    import chess.pgn

    g, a, educ, plan, *_ = production
    cfg, cache, exe = production[-3:]
    game = chess.pgn.read_game(io.StringIO((BASE / "fixtures/opera.pgn").read_text()))
    i = int(plan["parallel"][0]["origin"][1:])
    root = game
    for _ in range(i):
        root = root.next()
    board = root.board()
    alt = next(m for m in board.legal_moves if m != root.next().move)
    node = root.add_variation(alt)
    board.push(alt)
    node.add_variation(next(iter(board.legal_moves)))
    text = str(game)
    annotated = chesswork.ingest(text)
    out = signature.build(annotated, a, educ, cfg, text, cache, exe)
    signature_review.validate(annotated, a, out)
    c = next(x for x in out["parallel"] if x["origin"] == f"p{i}")
    assert c["source"] == "PGN variation" and c["alternative"][0] == alt.uci()
    assert any(
        t["name"] == "analyze_candidate_move" and t["id"] in c["evidence"]
        for t in out["tools"]
    )


def test_actual_maneuver_has_two_moves_by_same_piece():
    g = chesswork.ingest('[Result "*"]\n\n1. Nf3 d5 2. Ne5 *')
    item = signature.map_for(g, 0, set(), ["route"])
    assert item["diagram"]["moves"] == ["g1f3", "d7d5", "f3e5"]
    assert signature.map_for(g, 1, set(), ["route"]) is None


def test_metered_candidate_selection_is_capped_and_recorded(tmp_path, monkeypatch):
    import json
    from beyond_the_move.providers import cloud
    from beyond_the_move.storage import read

    calls = []

    def mock_post(url, payload, headers, timeout):
        calls.append(payload)
        return {
            "usageMetadata": {"promptTokenCount": 42, "totalTokenCount": 46},
            "candidates": [
                {"content": {"parts": [{"text": json.dumps({"uci": "e2e4"})}]}}
            ],
        }

    monkeypatch.setenv("GEMINI_API_KEY", "fixture")
    monkeypatch.setattr(cloud, "post", mock_post)
    choices = {"choices": [{"uci": "e2e4"}]}
    ledger = tmp_path / "ledger.json"
    with pytest.raises(ValueError, match="budget"):
        cloud.Gemini(cloud.Budget(ledger, 0)).choose("brief", choices, 2)
    assert not calls
    model = cloud.Gemini(cloud.Budget(ledger, 0.01))
    assert model.choose("brief", choices, 2) == "e2e4"
    assert model.choice_input_tokens == 42 and model.choice_output_tokens == 4
    assert (
        read(ledger)[0]["status"] == "metered"
        and calls[0]["generationConfig"]["maxOutputTokens"] == 128
    )
