import argparse
import os
import shutil
import sys
from pathlib import Path

from .pipeline import ProductionOrchestrator, STAGES
from .storage import ROOT, read


def main():
    if sys.argv[1:2] == ["preview"]:
        from .preview import preview

        cmd = argparse.ArgumentParser(
            description="Render a single scene from an existing measured timeline"
        )
        cmd.add_argument("--run", type=Path, required=True)
        cmd.add_argument("--scene", required=True)
        args = cmd.parse_args(sys.argv[2:])
        print(preview(args.run, args.scene))
        return
    parser = argparse.ArgumentParser(
        description="Produce a narrated chess film from one PGN."
    )
    parser.add_argument("action", choices=["produce"])
    parser.add_argument("--pgn", default="-", help="PGN path or - for stdin")
    parser.add_argument("--through", choices=STAGES, default="report")
    parser.add_argument("--rerun", choices=STAGES)
    parser.add_argument("--config", type=Path)
    parser.add_argument(
        "--draft", type=Path, help="Recorded Gemini response for replay mode"
    )
    parser.add_argument(
        "--edits", type=Path, help="Reviewed, revision-bound beat replacements"
    )
    parser.add_argument("--llm", choices=["reference", "gemini", "replay"])
    parser.add_argument("--tts", choices=["local", "neural2"])
    parser.add_argument("--voice")
    parser.add_argument("--depth", type=int)
    parser.add_argument("--max-usd", type=float, default=0)
    parser.add_argument(
        "--evaluation",
        choices=[
            "always",
            "hidden",
            "after_commentary",
            "after_challenge",
            "after_variation",
        ],
    )
    parser.add_argument("--edition", type=int, choices=[1, 2, 3])
    parser.add_argument("--root", type=Path, default=None)
    args = parser.parse_args()
    cfg = read(ROOT / "presets/opera.json")
    if args.config:
        cfg.update(read(args.config))
    cfg.update(
        {
            k: v
            for k, v in vars(args).items()
            if k in ("depth", "llm", "tts", "voice", "max_usd") and v is not None
        }
    )
    cfg["draft"] = args.draft or cfg.get("draft")
    cfg["edits"] = args.edits or cfg.get("edits")
    cfg.setdefault("llm", "reference")
    cfg.setdefault("tts", "local")
    cfg["edition"] = args.edition or cfg.get(
        "edition", 1 if cfg["llm"] == "replay" else 2
    )
    if args.evaluation:
        cfg["education"] = {
            **cfg.get("education", {}),
            "evaluation_mode": args.evaluation,
        }
    cfg.setdefault(
        "voice",
        (
            "en-US-Neural2-F"
            if cfg["tts"] == "neural2"
            else "Samantha" if shutil.which("say") else "en-us"
        ),
    )
    bundled = Path(".tools/stockfish/stockfish-macos-universal").resolve()
    engine = os.getenv("STOCKFISH_PATH") or (
        str(bundled) if bundled.is_file() else shutil.which("stockfish")
    )
    if not engine:
        parser.error("Install Stockfish or set STOCKFISH_PATH")
    cfg.update(
        stockfish=engine,
        engine_name="Stockfish 19" if ".tools/" in engine else "Stockfish",
    )
    if not Path(engine).is_file():
        parser.error("Install Stockfish or set STOCKFISH_PATH")
    if not 0 <= cfg["max_usd"] <= 1:
        parser.error("Pilot budget must be between zero and one US dollar")
    if not 1 <= cfg["depth"] <= 40 or not 1 <= cfg["fps"] <= 60:
        parser.error("Unsupported depth or frame rate")
    text = (
        sys.stdin.read()
        if args.pgn == "-"
        else Path(args.pgn).read_text(encoding="utf-8-sig")
    )
    home = Path(
        os.environ.get(
            "BTM_STATE_DIR", str(Path(__file__).resolve().parents[2] / ".btm")
        )
    )
    run = ProductionOrchestrator(
        args.root
        or Path(
            f"production/phase{cfg['edition']}" if cfg["edition"] >= 2 else "production"
        ),
        home,
        cfg,
        args.through,
        args.rerun,
    ).produce(text)
    print(run.resolve())


if __name__ == "__main__":
    main()
