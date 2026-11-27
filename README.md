# Beyond the Move

Turn a PGN into a narrated, subtitled chess film. The CLI analyzes every played move, builds an educational storyboard, records the narration and renders a standalone 1080p MP4.

[Play the Phase 2 Opera Game](production/phase2/opera-6b0acae615ba91fb/output/final_video.mp4) · [Play Réti–Tartakower](production/phase2/game-7049fba5151ec9de/output/final_video.mp4) · [Phase 2 report](PHASE_2_REPORT.md) · [Implementation status](IMPLEMENTATION_STATUS.md)

## Phase 3 signature films

Generate a narrated video from a new PGN using the local signature profile:

```sh
.venv/bin/btm produce --config profiles/signature.json --pgn "/path/to/game.pgn" --max-usd 0
```

Open `output/final_video.mp4` inside the directory printed by the CLI. The profile selects split-board comparisons, Alex/Sam discussions, detective rewinds, viewer challenges and strategic maps from each game's verified analysis. The supplied voices are for macOS. Change the voice IDs for your speech adapter when running elsewhere. Implementation details, feature switches, output contracts and production results are in the [Phase 3 guide](design/phase-3.md) and [implementation report](PHASE_3_REPORT.md).

## Generate a video from your PGN

From this existing checkout, replace the quoted path with your PGN file. The default providers run locally.

```sh
.venv/bin/btm produce --pgn "/path/to/my-game.pgn" --max-usd 0
```

The command prints the production directory. Open `output/final_video.mp4` inside it. The matching subtitles are `output/subtitles.srt`. To review the choices before recording, use `--through storyboard` and inspect `content/education.json` and `content/storyboard.json`. Run the original command to finish. To adjust the countdown, number of questions or scoring thresholds, copy [the educational profile](profiles/education.json) and pass it with `--config`. See [configuration and evaluation modes](design/phase-2.md).

## Local setup

Run the commands from the project directory. The tested platform is macOS arm64 with Python 3.10. The renderer uses FFmpeg with libx264, AAC, loudnorm and ebur128. It uses the FFmpeg on PATH or falls back to the imageio-ffmpeg binary. Install ffprobe for the additional container-level sync check. Stockfish runs as a separate UCI process.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[cloud,test]'
brew install stockfish ffmpeg
btm --help
```

The existing workspace already has the CLI, fonts, engine and dependencies. Run `.venv/bin/btm` directly there. Linux users can install Stockfish, FFmpeg and espeak-ng from the distribution, then choose an installed espeak voice with `--voice en-us`. macOS uses Samantha via `say`. Speech synthesis needs access to the operating system’s installed voices. The producer checks the generated PCM for real audio.

For the pilot, the engine search used the official Stockfish 19 macOS universal build with embedded networks. The release archive SHA-256 is `a1f0e3bcc5a6927a11fe6fc8e54a779754645f3c2bae2cf13420fd1957adaa77`. The CLI checks STOCKFISH_PATH, the unpacked pilot executable under .tools/stockfish, then PATH. Use the same build for reproducible principal variations. The pilot program records the executable digest in the analysis. [Stockfish 19 release](https://github.com/official-stockfish/Stockfish/releases/tag/sf_19)

## Produce a film

```sh
# Reproduce the archived Phase 1 pilot with its reviewed draft.
btm produce --pgn fixtures/opera.pgn --config profiles/opera-replay.json --root production/pilot

# Analyze another game and generate a narrated film with local providers.
btm produce --pgn fixtures/second.pgn --depth 9

# Read PGN text from stdin. Stop after analysis for inspection.
btm produce --pgn - --through analysis < fixtures/second.pgn
```

Each PGN receives a production directory keyed by its source digest. Different output roots allow editorial cuts of the same game to coexist. The CLI accepts one standard-chess game per input, including custom FEN, comments, numerical annotations, clocks and legal nested variations. The exact input tree is preserved as the original PGN. Input variations stay distinct from the engine-selected lines shown in the film.

The Opera preset uses depth 18, three candidate moves where legal, and depth 22 for the selected alternative roots. A played move missing from the top candidates receives a separate restricted root search. Evaluations are normalized to White, including positions where Black is to move. Mate and terminal results have explicit types. The eight-minute runtime is an editorial target for the Opera pilot. Other games follow their measured narration lengths.

For new games, the local commentator compares each position with the one before it and with recent moves. For example, a recapture can create doubled pawns, open a bishop’s diagonal, or send a previously attacked piece to safety. Recent explanations influence which verified detail gets narrated next. The closing lessons use these examples to teach a principle. To inspect the wording before synthesizing speech, run the same command with `--through commentary` and open `content/production_script.json` in the printed production folder.

## Providers and spending limits

The default local text provider uses the Opera reference script for the matching move sequence and deterministic positional explanations for other games. The replay provider reuses a recorded Gemini response only when its input digest matches. The Google profile uses Gemini and Cloud Neural2. Copy .env.example for reference and **export** the needed variables in the invoking shell. The CLI reads process environment variables. An environment file is never loaded implicitly.

Gemini reads GEMINI_API_KEY. The tested live model was gemini-3.1-flash-lite. BTM_GEMINI_MODEL can select a model with a configured rate card. Neural2 requires Cloud Text-to-Speech enabled, billing on the project, and Application Default Credentials with access to that service. Use your existing credential setup or `gcloud auth application-default login` locally. GOOGLE_APPLICATION_CREDENTIALS can refer to an existing credential file. Keep keys, tokens and credential files outside the repository. The example voice is en-US-Neural2-F. [Cloud TTS authentication](https://cloud.google.com/text-to-speech/docs/authentication) · [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing) · [Cloud TTS pricing](https://cloud.google.com/text-to-speech/pricing)

The US$1 ceiling applied to the Phase 1 pilot only. The Phase 2 examples run with zero paid API budget. Use a cloud profile only after establishing a separate spending allowance.

The default spend limit is zero. Each request reserves an upper bound before transmission under a file lock. A successful Gemini call reconciles provider-reported token counts. Neural2 estimates charges from the submitted characters. Ambiguous failures retain reservations across reruns. The shared pilot ledger is .btm/pilot-ledger.json in this checkout, independent of production output roots. Use the same state directory for all attempts under one budget. The ledger controls requests from this application and excludes provider credits and taxes. Copies of the project on separate machines do not share a ledger.

## Review, edit and resume

`--through` stops after a named stage. `--rerun` forces that stage on the next invocation. Reuse the same PGN, settings and output root. Ctrl-C cancels the foreground process. A later invocation verifies the stored receipts and resumes. An interrupted paid request keeps its reservation. Stage errors preserve completed upstream artifacts and identify the failing stage in last_failure.json.

```sh
btm produce --pgn fixtures/opera.pgn --config profiles/opera-replay.json --root production/pilot --through storyboard
btm produce --pgn fixtures/opera.pgn --config profiles/opera-replay.json --root production/pilot --rerun timeline
btm preview --run production/pilot/opera-6b0acae615ba91fb --scene m33
```

A scene preview requires a completed timeline and produces visuals/previews/SCENE.mp4. It can be generated before rendering the full film. Voice, phrase and measured samples are cached independently. The compositor retains the sparse frames and durations for each scene. All media in the released MP4 is self-contained.

The raw provider script is content/commentary.json. Edits are supplied as an overlay bound to the game SHA-256 and the original script digest. See fixtures/opera-reviewed-edits.json for the format. Add replacements under beat IDs, preserving the spoken move prefix for actual moves. The digest is SHA-256 over Python’s `json.dumps(script, sort_keys=True).encode()`. Pass the overlay with `--edits path.json`. Review content/production_script.json for the effective text. A new draft needs its own review and digest. The director and renderer consume the effective text.

## Production artifacts

| Location | Contents |
|---|---|
| input | Original PGN, validated mainline and FEN paths, headers, resolved settings |
| analysis | Stockfish candidates, played scores, PVs, importance, branch origins and endpoints, geometric attacks, pins, open files, legal captures and evaluation history |
| content | Role briefs, coach notes, narrative, draft and reviewed scripts, board events, verified positions and measured timeline |
| audio | Sentence boundaries, per-beat WAVs and continuous mono PCM narration |
| visuals | Reusable scene frames, preview clips on request and decode measurements |
| output | H.264/AAC MP4, SRT, transcript, chapters, quality report, usage summary and ffprobe metadata when available |
| manifest.json and progress.jsonl | Stage receipts, content hashes, timings and cache use |

## Logical components

| Component | Structured input | Output |
|---|---|---|
| Chess Coach | Game tree, engine rows and lines | Evidence-linked teaching notes for each ply |
| Storytelling | Whole game and ranked notes | Theme, turning points, chapters and lessons |
| Commentary | Coach notes, narrative and text-provider adapter | Beat script with evidence and display/spoken forms |
| Video Director | Game, script and verified branch paths | Game and alternative lanes, labels, reveal pauses, speech anchors and overlays |
| Quality Review | Game, analysis, script and storyboard | Replayed scene endpoints or a specific validation failure |
| Production Orchestrator | PGN, provider configuration, stage and budget | Per-game artifacts, progress, receipts, media and quality status |

Each role has its own brief in src/beyond_the_move/agents/prompts. Commentary sends its brief to the selected text provider. The other Phase 1 roles use deterministic Python policies with corresponding reviewable briefs. Entry points for new providers are the TextProvider and SpeechProvider protocols in src/beyond_the_move/providers. Core chess rules and the renderer have no cloud SDK dependency. Versioned JSON contracts are in src/beyond_the_move/schemas.

## Tests and attribution

```sh
python -m pytest -q
```

The end-to-end test uses real Stockfish, a short generated speech fixture and real H.264/AAC encoding. Other tests cover chess rules, agent boundaries, provider contracts, budget reservations, measured timing, branch restoration and resume behavior. Stockfish-dependent tests skip explicitly when the engine is unavailable. The delivered films used actual synthesized speech.

The board layout, commentary edits and animations are project assets. Piece glyphs and text use the bundled DejaVu Sans font, with the accompanying license in src/beyond_the_move/assets/LICENSE_DEJAVU. The film uses synthetic narration and has no music track. The Opera fixture follows two matching published game scores. [Opera Game score](https://www.optichess.com/learn/opera-game/) · [Comparison score](https://www.chessage.com/famous-games/opera-game)

The project has no publishing operation. The final report leaves editorial sign-off with the viewer.

## Keeping credentials out of Git

This checkout uses Git hooks to scan staged file contents, commit messages, and the history behind outgoing refs. It also blocks private paths such as runtime logs, production traces, shell histories and credential files even when force-added. Gitleaks checks content independently of the filename, including `.env.example`. Hook errors identify the affected Git object without printing the matched value.

Set up each new clone on macOS with:

```sh
brew install gitleaks
python3 scripts/secret_guard.py install
```

On other platforms, install Gitleaks 8.30 or later and run the same Python installer. Repeat the installer after updating the guard. Run `python3 scripts/secret_guard.py history` to audit all locally reachable refs. Server-side GitHub push protection provides a separate check for supported credential formats. Keep live credentials in environment variables or external credential files. Revoke or rotate an exposed key if it has already been shared.
