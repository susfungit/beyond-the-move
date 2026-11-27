import json
import os
import shutil
import time
from pathlib import Path

from . import audio, chesswork, positions as position_features
from .audit import media_checks
from . import educational, signature, signature_scenes, signature_review
from jsonschema.exceptions import ValidationError
from .agents.education import coaching_plan
from .agents import coach, commentary, director, prompt, review, story
from .providers.cloud import Budget, Gemini, Neural2
from .providers.local import ArchivedText, ReferenceText, SystemSpeech
from .storage import (
    ROOT,
    VALIDATE,
    artifact,
    digest,
    file_hash,
    lock,
    read,
    save,
    write,
)

STAGES = [
    "game",
    "analysis",
    "coach",
    "signature",
    "narrative",
    "commentary",
    "storyboard",
    "review",
    "audio",
    "timeline",
    "render",
    "report",
]


def correct_once(
    build,
    verify,
    path,
    role,
    *,
    repair=None,
    errors=(ValueError, KeyError, ValidationError),
):
    candidate = None
    for attempt in range(2):
        try:
            candidate = build() if attempt == 0 or repair is None else repair(candidate)
            verify(candidate)
            return candidate
        except errors as exc:
            checks = read(path) if path.exists() else []
            checks.append(dict(responsible=role, attempt=attempt + 1, error=str(exc)))
            save(path, checks)
            if attempt:
                raise


def ffmpeg_path():
    import imageio_ffmpeg

    return (
        os.getenv("FFMPEG_PATH")
        or shutil.which("ffmpeg")
        or imageio_ffmpeg.get_ffmpeg_exe()
    )


class ProductionOrchestrator:
    def __init__(self, root, cache, config, through="report", rerun=None):
        self.root = Path(root)
        self.cache = Path(cache)
        self.config = config
        self.through = through
        self.rerun = rerun

    def produce(self, text):
        game = chesswork.ingest(text)
        run = self.root / (
            ("opera" if chesswork.opera(game) else "game") + "-" + game["game_id"]
        )
        run.mkdir(parents=True, exist_ok=True)
        with lock(run / ".lock"):
            self._execute(run, text, game)
        return run

    def _execute(self, run, text, g):
        cfg = self.config
        gid = g["game_id"]
        opts = (
            educational.settings(cfg.get("education", {}))
            if cfg.get("edition") in (2, 3)
            else None
        )
        sigcfg = (
            signature.settings(cfg.get("signature", {}))
            if cfg.get("edition") == 3
            else None
        )
        if self.through == "signature" and not sigcfg:
            raise ValueError("The signature stage requires edition 3")
        sig = None
        categories = sigcfg["categories"] if sigcfg else None
        plan = None
        executable = cfg["stockfish"]
        ledger = Budget(
            self.cache / ("phase3-ledger.json" if sigcfg else "pilot-ledger.json"),
            cfg["max_usd"],
            game_id=gid if sigcfg else None,
        )
        llm = Gemini(ledger) if cfg["llm"] == "gemini" else ReferenceText()
        if cfg["llm"] == "replay":
            llm = ArchivedText(cfg["draft"])
        tts = (
            Neural2(ledger, cfg["voice"])
            if cfg["tts"] == "neural2"
            else SystemSpeech(cfg["voice"], ffmpeg_path())
        )
        engine = dict(
            build=cfg["engine_name"] + " " + file_hash(executable),
            nnue="embedded",
            **{
                k: cfg[k]
                for k in ("depth", "critical_depth", "threads", "multipv", "hash_mb")
            },
        )
        profile = artifact(
            "configuration",
            gid,
            **{
                k: cfg[k]
                for k in (
                    "audience",
                    "style",
                    "locale",
                    "voice",
                    "pronunciations",
                    "theme",
                    "fps",
                    "target_seconds",
                    "variation_count",
                    "challenge_count",
                    "max_usd",
                )
            },
            evaluation="hidden" if opts else cfg["evaluation"],
            engine=engine,
            llm=dict(
                adapter=cfg["llm"],
                model=getattr(llm, "model", "reference"),
                credential_env="GEMINI_API_KEY" if cfg["llm"] == "gemini" else None,
            ),
            tts=dict(
                adapter=cfg["tts"],
                model=cfg["voice"],
                credential_env=(
                    "GOOGLE_APPLICATION_CREDENTIALS"
                    if cfg["tts"] == "neural2"
                    else None
                ),
            ),
        )
        if opts:
            profile.update(
                schema_version="0.2", evaluation=opts["evaluation_mode"], education=opts
            )
            VALIDATE(profile)
        if sigcfg:
            profile.update(schema_version="0.3", signature=sigcfg)
            VALIDATE(profile)
        write(run / "input/game.pgn", text)
        save(run / "input/configuration.json", profile)
        manifest_path = run / "manifest.json"
        manifest = read(manifest_path) if manifest_path.exists() else {}

        def stage(name, path, inputs, make, dependencies=()):
            path = run / path
            stamp = digest(inputs)
            receipt = manifest.get(name, {})
            cached = (
                self.rerun != name
                and path.exists()
                and receipt.get("key") == stamp
                and file_hash(path) == receipt.get("hash")
                and all(
                    (run / p).is_file() and file_hash(run / p) == h
                    for p, h in receipt.get("files", {}).items()
                )
            )
            start = time.monotonic()
            if cached:
                value = read(path)
            else:
                print("Running", name, flush=True)
                # Superseded outputs must never be mistaken for a completed new production.
                manifest["_state"] = {"status": "in_progress", "stage": name}
                save(manifest_path, manifest)
                try:
                    value = make()
                    if "schema_version" in value:
                        VALIDATE(value)
                    save(path, value)
                    deps = (
                        dependencies(value) if callable(dependencies) else dependencies
                    )
                    manifest[name] = dict(
                        key=stamp,
                        hash=file_hash(path),
                        seconds=round(time.monotonic() - start, 3),
                        files={str(p): file_hash(run / p) for p in deps},
                    )
                    manifest["_state"] = {"status": "completed_stage", "stage": name}
                    save(manifest_path, manifest)
                    failure = run / "last_failure.json"
                    if failure.exists() and read(failure).get("stage") == name:
                        failure.unlink()
                except Exception as error:
                    save(
                        run / "last_failure.json",
                        dict(stage=name, error=str(error), status="incomplete"),
                    )
                    raise
            if cached and "schema_version" in value:
                VALIDATE(value)
            with (run / "progress.jsonl").open("a") as stream:
                stream.write(
                    json.dumps(
                        dict(
                            stage=name,
                            cached=cached,
                            seconds=round(time.monotonic() - start, 3),
                        )
                    )
                    + "\n"
                )
            return value

        def source(*names):
            return [file_hash(ROOT / name) for name in names]

        stage("game", "input/game.json", [g], lambda: g)
        if self.through == "game":
            return
        a = stage(
            "analysis",
            "analysis/move_analysis.json",
            [
                g,
                engine,
                cfg["variation_count"],
                opts,
                source("chesswork.py", "educational.py", "relationships.py"),
            ],
            lambda: chesswork.analyze(
                g,
                engine,
                executable,
                self.cache / "engine",
                cfg["variation_count"],
                opts,
            ),
        )
        save(
            run / "analysis/positional_features.json",
            position_features.supplements(g, a),
        )
        save(
            run / "content/role_contracts.json",
            {
                role: prompt(role)
                for role in (
                    "coach",
                    "story",
                    "commentary",
                    "director",
                    "review",
                    "orchestrator",
                    *(("alex", "sam", "detective", "explorer") if sigcfg else ()),
                )
            },
        )
        if self.through == "analysis":
            return
        c = stage(
            "coach",
            "content/coach.json",
            [
                g,
                a,
                bool(sigcfg),
                prompt("coach"),
                source("agents/coach.py", "assets/opera.json"),
            ],
            lambda: coach.prepare(g, a, use_archive=not sigcfg),
        )
        if opts:
            plan = coaching_plan(
                g,
                a,
                c["notes"],
                opts,
                cfg["challenge_count"],
                cfg["audience"],
                categories,
            )
            VALIDATE(plan)
            save(run / "content/education.json", plan)
        if self.through == "coach":
            return
        if sigcfg:
            payload = json.dumps(
                {k: v["explanation"] for k, v in c["notes"].items()}, ensure_ascii=False
            )
            forecast = {
                "currency": "USD",
                "incremental_requests_authorized_by_this_run": cfg["max_usd"] > 0,
                "max_usd": cfg["max_usd"],
                "text_input_utf8_bytes": len(payload.encode()),
                "illustrative_flash_lite_draft_usd": round(
                    (len(payload.encode()) + 1400) * 0.00000025 + 4096 * 0.0000015, 6
                ),
                "collaboration_token_ceiling": sigcfg["tokens"],
                "illustrative_collaboration_upper_usd": round(
                    sigcfg["tokens"] * 0.0000025, 6
                ),
                "configured_llm": cfg["llm"],
                "configured_tts": cfg["tts"],
            }
            save(run / "traces/cost_forecast.json", forecast)

        if sigcfg:
            agent_sources = source(
                "agent_tools.py",
                "signature.py",
                "strategy.py",
                "agents/investigators.py",
                "agents/evidence_language.py",
                "agents/commentary.py",
                "signature_review.py",
                "providers/cloud.py",
            )

            def investigate():
                result = signature.build(
                    g,
                    a,
                    plan,
                    sigcfg,
                    text,
                    self.cache / "investigator",
                    executable,
                    llm if sigcfg["agent_backend"] == "provider" else None,
                    cfg["target_seconds"],
                )
                signature_review.validate(g, a, result)
                return result

            sig = stage(
                "signature",
                "analysis/signature.json",
                [
                    g,
                    a,
                    plan,
                    sigcfg,
                    agent_sources,
                    cfg["target_seconds"],
                    profile["llm"],
                    [prompt(r) for r in ("alex", "sam", "detective", "explorer")],
                ],
                investigate,
            )
            signature_review.validate(g, a, sig)
            save(run / "traces/tool_execution.json", sig["tools"])
            save(run / "traces/agent_execution.json", sig["runs"])
            save(run / "traces/production_costs.json", sig["usage"])
            save(run / "content/narrative_plan.json", sig["narrative"])
            if self.through == "signature":
                return

        def outline():
            result = story.outline(g, c, plan)
            if sig:
                result["theme"] = sig["narrative"]["theme"]
                result["turning_points"] = [
                    g["mainline"][int(ref[1:])]["id"]
                    for ref in sig["narrative"]["turning_points"]
                ]
            return result

        n = stage(
            "narrative",
            "content/narrative.json",
            [
                c,
                plan,
                sig["narrative"] if sig else None,
                prompt("story"),
                source("agents/story.py", "agents/education.py"),
            ],
            outline,
        )
        if self.through == "narrative":
            return

        def compose(writer):
            result = commentary.script(
                g, c, n, writer, plan, signature_edition=bool(sig)
            )
            return (
                signature_scenes.enrich_script(result, g, sig, plan) if sig else result
            )

        def make_script():
            draft = lambda: compose(llm)
            if not plan:
                return draft()
            refs = (
                {f["id"] for f in a["facts"]}
                | set(g["sources"])
                | {line["id"] for line in a["variations"]}
            )
            return correct_once(
                draft,
                lambda script: review.verify_beats(g, script, refs),
                run / "content/corrections.json",
                "commentary",
                repair=lambda _: compose(ReferenceText()),
                errors=(review.ScriptError,),
            )

        t = stage(
            "commentary",
            "content/commentary.json",
            [
                n,
                c,
                plan,
                profile["llm"],
                file_hash(cfg["draft"]) if cfg["llm"] == "replay" else None,
                prompt("commentary"),
                sig,
                source("agents/commentary.py", "signature_scenes.py"),
            ],
            make_script,
        )
        edits = read(cfg["edits"]) if cfg.get("edits") else None
        if edits:
            if edits["game_sha256"] != g["source_sha256"] or edits[
                "script_digest"
            ] != digest(t):
                raise ValueError(
                    "These editorial changes belong to a different game or script revision"
                )
            approved = edits["beats"]
            known = {b["id"] for b in t["beats"]}
            if set(approved) - known:
                raise ValueError("Unknown edited beat")
            for beat in t["beats"]:
                if beat["id"] in approved:
                    replacement = approved[beat["id"]]
                    beat.update(display=replacement, spoken=replacement)
                    if len(beat["claims"]) == 1:
                        beat["claims"][0]["text"] = replacement
        VALIDATE(t)
        save(run / "content/production_script.json", t)
        if self.through == "commentary":
            return

        def make_board():
            board = director.storyboard(g, a, t, cfg["challenge_count"], plan)
            return signature_scenes.direct(board, g, sig, plan) if sig else board

        def verify_board(board):
            if sig:
                signature_review.validate_cut(g, sig, t, board)
            return review.verify(g, a, t, board, plan, categories)

        def verified_board():
            # Only deterministic editorial reconstruction is retried; inference and billing are outside this loop.
            return (
                correct_once(
                    make_board,
                    verify_board,
                    run / "content/corrections.json",
                    "director",
                )
                if plan
                else make_board()
            )

        b = stage(
            "storyboard",
            "content/storyboard.json",
            [
                t,
                a,
                cfg["challenge_count"],
                prompt("director"),
                plan,
                sig,
                source(
                    "agents/director.py",
                    "agents/review.py",
                    "signature_scenes.py",
                    "signature_review.py",
                ),
            ],
            verified_board,
        )
        if self.through == "storyboard":
            return
        positions = stage(
            "review",
            "content/verified_positions.json",
            [b, g, a, t, prompt("review"), source("agents/review.py")],
            lambda: verify_board(b),
        )
        if self.through == "review":
            return
        identity = [
            profile["tts"],
            "sentence-pcm48-v1",
            "149wpm" if cfg["tts"] == "local" else "rate-0.96",
        ]
        if sig:
            phrases = {
                (beat["speaker"], audio.pronounce(phrase, cfg["pronunciations"]))
                for beat in t["beats"]
                for phrase in audio.sentences(beat["spoken"])
            }
            forecast["illustrative_neural2_usd"] = round(
                sum(len(v.encode()) for _, v in phrases) * 0.000016, 6
            )
            save(run / "traces/cost_forecast.json", forecast)
        speakers = {}
        if sigcfg and sigcfg["dual"]:
            for name, voice in sigcfg["voices"].items():
                adapter = (
                    Neural2(ledger, voice)
                    if cfg["tts"] == "neural2"
                    else SystemSpeech(voice, ffmpeg_path())
                )
                speakers[name] = (
                    adapter,
                    [dict(profile["tts"], model=voice), *identity[1:]],
                )
        aud = stage(
            "audio",
            "audio/narration.json",
            [
                b,
                t,
                identity,
                {k: v[1] for k, v in speakers.items()},
                profile["pronunciations"],
                source("audio.py"),
            ],
            lambda: audio.synthesize(
                run,
                self.cache / "speech",
                t,
                b,
                tts,
                identity,
                profile["pronunciations"],
                speakers,
            ),
            lambda v: [
                "audio/phrase_cues.json",
                *[clip["path"] for clip in v["clips"]],
            ],
        )
        if self.through == "audio":
            return
        tl = stage(
            "timeline",
            "content/timeline.json",
            [b, aud, manifest["audio"]["files"], cfg["fps"], source("audio.py")],
            lambda: audio.timeline(run, b, aud, cfg["fps"]),
            ["output/subtitles.srt", "output/chapters.txt", "audio/mixed_audio.wav"],
        )
        if self.through == "timeline":
            return
        from . import media

        video = stage(
            "render",
            "visuals/render.json",
            [
                tl,
                b,
                positions,
                g,
                manifest["timeline"]["files"],
                source(
                    "media.py",
                    "broadcast.py",
                    "signature_media.py",
                    "strategy.py",
                    "assets/DejaVuSans.ttf",
                ),
            ],
            lambda: media.render(run, g, b, tl, positions, ffmpeg_path()),
            ["output/final_video.mp4", "output/transcript.txt"],
        )
        if self.through == "render":
            return

        def report():
            paid = (
                read(ledger.path)
                if ledger.path.exists()
                and (cfg["llm"] == "gemini" or cfg["tts"] == "neural2")
                else []
            )
            if sig:
                paid = [r for r in paid if r.get("game_id") == gid]
            checks = [
                dict(id=k, status="pass", detail=v, references=[])
                for k, v in video["checks"].items()
            ]
            checks.extend(media_checks(run, tl, video))
            if not sig and chesswork.opera(g):
                checks.append(
                    dict(
                        id="pilot_duration",
                        status="pass" if 420 <= video["seconds"] <= 600 else "fail",
                        detail=f"Pilot duration {video['seconds']:.2f} seconds.",
                        references=[],
                    )
                )
            checks.append(
                dict(
                    id="editorial",
                    status="warning",
                    detail="Review the script, audible delivery and film before publishing.",
                    references=[],
                )
            )
            metered = [r for r in paid if r["status"] == "metered"]
            archive = (
                llm.record.get("origin_usage", {})
                if isinstance(llm, ArchivedText)
                else {}
            )
            save(
                run / "output/api_usage.json",
                dict(
                    current_run_provider=cfg["llm"],
                    metered_ledger_usd=sum(float(r["usd"]) for r in metered),
                    outstanding_reservations_usd=sum(
                        float(r["usd"]) for r in paid if r["status"] == "reserved"
                    ),
                    archived_draft_usage=archive,
                    note="Metered amounts use published rates, excluding credits. Reservations count against the cap until reconciled.",
                ),
            )
            return artifact(
                "report",
                gid,
                engine_seconds=manifest["analysis"]["seconds"],
                render_seconds=manifest["render"]["seconds"],
                input_tokens=sum(r.get("input_tokens", 0) for r in paid),
                output_tokens=sum(r.get("output_tokens", 0) for r in paid),
                tts_units=sum(r.get("characters", 0) for r in paid),
                estimated_usd=sum(float(r["usd"]) for r in paid),
                scene_count=len(b["scenes"]),
                validated_lines=len(a["variations"]),
                coverage=1,
                checks=checks,
                artifacts=manifest["render"]["files"],
                status=(
                    "failed"
                    if any(c["status"] == "fail" for c in checks)
                    else "awaiting_review"
                ),
            )

        stage(
            "report",
            "output/production_report.json",
            [
                source("audit.py", "pipeline.py"),
                video,
                profile["llm"],
                profile["tts"],
                manifest["render"]["hash"],
                read(ledger.path) if ledger.path.exists() else [],
            ],
            report,
        )
