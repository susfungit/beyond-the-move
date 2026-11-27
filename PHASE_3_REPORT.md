# Beyond the Move Phase 3 implementation report

## Executive summary

The existing CLI now creates signature films from PGN input. The three demonstrations use the same code and profile. Stockfish supplies the scores, each investigator chooses from legal continuations, and the renderer plays a measured, speaker-labelled storyboard. All three films reached the automated media and chess checks with full mainline coverage. They are available locally for editorial review.

## Baseline and reuse

Development started from local commit `4b153c1`. All 55 baseline tests passed. The review included the existing prompts and schemas, archived pilot and educational reports, generated game analysis, timelines, scripts and media outputs. The educational edition supplied the Coach's move evidence and ranked decisions, single-board branches, viewer questions, evaluation graph, subtitles, script review, staged receipts and FFmpeg pipeline. Two constraints surfaced in the existing media path. Only the first beat supplied a scene's captions, and all speech used one voice identity. Both paths now support multiple turns. Existing edition 1, 2 and 3 entry points are covered by real-engine and encoder integration tests.

## Demonstration films

The signature columns count split comparisons, studio discussions, detective investigations and strategic maps, in that order.

| Film | Actual half-moves | Duration | Scenes | Signature counts | Challenges |
|---|---:|---:|---:|---|---:|
| [Morphy’s Opera Game](production/phase3/opera-6b0acae615ba91fb/output/final_video.mp4) | 33 | 9:26.88 | 71 | 2 / 2 / 1 / 3 | 3 |
| [Donald Byrne–Bobby Fischer](production/phase3/game-5ec37bae984619d7/output/final_video.mp4) | 82 | 16:01.67 | 122 | 2 / 2 / 1 / 3 | 3 |
| [José Raúl Capablanca–Saviely Tartakower](production/phase3/game-e357a5fbcf8216d9/output/final_video.mp4) | 103 | 17:31.38 | 143 | 2 / 2 / 1 / 3 | 3 |

The full films use H.264/yuv420p video at 1920 × 1080 and 24 fps with 48 kHz AAC audio. The player can open each MP4 independently. Each run also has a transcript, SRT, chapter timestamps, narrative plan, complete chess analysis, voice manifests, evidence traces, and production report.

| Film | Decoded frames | Caption cues | Integrated LUFS / peak dBTP | A/V end difference | Final render receipt time |
|---|---:|---:|---:|---:|---:|
| Morphy’s Opera Game | 13,605 | 188 | -16.1 / -1.5 | 0.0000 s | 87.8 s |
| Donald Byrne–Bobby Fischer | 23,080 | 323 | -16.0 / -1.5 | 0.0000 s | 132.4 s |
| José Raúl Capablanca–Saviely Tartakower | 25,233 | 359 | -16.1 / -1.5 | 0.0000 s | 134.9 s |

The renderer decodes the complete master and measures the decoded signal. The stream and frame counts above were also checked with ffprobe. Rerunning each final command hit all 12 stage caches and preserved the master. Render timings depend on cached frame recipes and other concurrent productions. The initial search depth was 18 for the Opera Game and 13 for the two longer games. All three used three root candidates and critical depth 22. Signature tools have a separate depth and time ceiling.

- **Morphy’s Opera Game.** Material against the initiative. The split sequences branch from cxb5 (p19), Qe6 (p27).
- **Donald Byrne–Bobby Fischer.** Material against the initiative. The split sequences branch from Bxb6 (p34), Kg1 (p68).
- **José Raúl Capablanca–Saviely Tartakower.** The race in the endgame. The split sequences branch from Qxe8+ (p48), Rg4 (p87).

The Opera Game has standalone previews for [a split comparison](production/phase3/opera-6b0acae615ba91fb/visuals/previews/parallel-v19.mp4), [a two-voice exchange](production/phase3/opera-6b0acae615ba91fb/visuals/previews/studio-p24.mp4) and [a detective rewind](production/phase3/opera-6b0acae615ba91fb/visuals/previews/case-p20.mp4). Frame sampling checked the labels, board focus, displayed speaker, captions and detective context. Each preview goes through an independent decode. The two new PGNs record their move-score sources in the Source tag. [Byrne–Fischer game score](https://www.chessworld.net/chessclubs/openingguide/game-of-the-century.asp) · [Capablanca–Tartakower game score](https://historicchessgames.com/games/new-york-1924-capablanca-tartakower-89/)

## Changes and ownership

| Files or directory | Implementation |
|---|---|
| `agent_tools.py`, `strategy.py` | Permission-checked requests, bounded engine queries, history, rule-derived diagrams, legal replay, evidence IDs and cache reuse. |
| `agents/investigators.py`, `agents/evidence_language.py`, four new files under `agents/prompts/` | Independent Alex and Sam candidate selection, bounded peer checks, objective-directed retrospective investigation and pedagogical variation selection. Analyst language describes verified move consequences. |
| `signature.py`, `agents/coach.py`, `agents/education.py`, `educational.py` | Edition defaults, narrative selection, temporal spacing, quiz categories, soft duration budget, opportunity ranking and optional supplied notes. |
| `signature_scenes.py`, `agents/commentary.py` | Commentary owns the final evidence-constrained dialogue; direction compiles the selected cuts, speaker turns, focus changes, historical returns and closing quiz recap. |
| `signature_review.py`, `agents/review.py` | Replay each lane, authenticate findings, rederive peer verdicts, check sources, past positions, maps, speaker turns and shot anchors. |
| `signature_media.py`, `broadcast.py`, `media.py`, `preview.py` | Existing board graphics, independent animations, overlays and chapter treatments, complete multibeat captions and correctly rebased preview timing. |
| `audio.py`, `providers/{__init__,local,cloud}.py` | Per-speaker WAV cache, voice IDs, sentence timing, acoustic cue, optional capped candidate provider, local speech recovery and reservations. |
| `cli.py`, `pipeline.py`, `storage.py`, `schemas/production-0.3.schema.json` | Edition switch, orchestration, stage and engine cache integrity, deadlines, traces, preflight and typed artifact validation. |
| `profiles/signature.json`, `fixtures/byrne-fischer.pgn`, `fixtures/capablanca-tartakower.pgn` | Reproducible demo inputs; the Opera fixture already existed. |
| `tests/test_signature.py`, `tests/test_end_to_end.py` | Unit, adversarial evidence, mock-provider, audio, integration, cache and legacy-edition regression coverage. |
| `README.md`, `AGENTS.md`, `IMPLEMENTATION_STATUS.md`, `design/phase-3.md`, this report | CLI walkthrough, contracts, configuration, architecture, six workflow diagrams, results and limitations. |

Paths for Python modules are relative to `src/beyond_the_move/`. The [production guide](design/phase-3.md) describes the shared operations and stable artifact contracts. The original six roles continue to coordinate production. Alex and Sam work from the same position with different selection policies and can agree. A second round can request a restricted search of the other candidate. The adjudication uses comparable depths and records uncertainty. The Detective tests a counterfactual and an earlier clue. The Explorer computes an educational comparison for validated branches. Each discretionary investigation can terminate as evidence-sufficient, limited, or unsupported.

## Costs and operational observations

The runs used Stockfish, the local reference commentary adapter and three installed macOS voices. Local speech needed separate per-voice caching. During simultaneous productions two native speech commands stalled. The adapter now serializes access to the shared macOS service, imposes a sentence timeout and retries once. Existing speech was reused after restarting the affected jobs.

Forecasts below are US dollars using the repository's illustrative draft and synthesis rate assumptions and unique spoken phrases per voice. They are useful for comparing run sizes. Actual cloud requests, model tokens, billable speech units and outstanding reservations for these demonstrations were zero. The selected investigator token ceiling was zero.

| Film | Investigator tool calls | Discussion rounds across scenes | Illustrative cloud draft | Illustrative cloud speech | Actual paid usage |
|---|---:|---:|---:|---:|---:|
| Morphy’s Opera Game | 23 | 4 | 0.0071 | 0.1002 | 0.00 |
| Donald Byrne–Bobby Fischer | 25 | 4 | 0.0080 | 0.1637 | 0.00 |
| José Raúl Capablanca–Saviely Tartakower | 23 | 4 | 0.0084 | 0.1800 | 0.00 |

## Verification and limitations

- The complete suite passed **98 tests** locally. Tests exercise invalid PVs, tampered evaluations and conclusions, peer-review evidence, rewind history, position restoration, all strategic map kinds, challenge hiding, ordered speaker samples, caption anchors, voice-specific caching, invalid provider selections, a mocked paid response, zero-dollar refusal, deadline and engine failures, and disk-cache reuse.
- Tool and agent traces capture durations and evidence IDs. Token totals are available per production. The local storyteller uses several grounded narrative patterns, and the challenge picker uses category and importance. A game-wide adaptive difficulty curriculum and unrestricted agent-authored dialogue remain partial.
- Actual local voices and media outputs were exercised on macOS. The live Gemini and Neural2 paths and Linux multi-voice delivery were not exercised in Phase 3. Configure voice names appropriate to the selected provider.
- Local commentary uses a finite set of chess explanations. Analysts can choose different moves and request more evidence; their depth and evidence limit what they can conclude. Detective and Explorer follow bounded local policies. The optional LLM can select an existing candidate; free-form agent tool programming is outside this implementation.
- The mainline is preserved even when the soft runtime target is exceeded. Long games take longer to narrate. Natural delivery, accessible teaching, small-screen comfort and the quality of the full edit still need human assessment. The media report retains an editorial warning.
- Strategic maps measure legal moves, material, pawn support or geometric influence. Positional compensation, long-term weak squares and causation remain interpretive. Heatmaps emphasize the center, move routes are short, and the final graph and quizzes inherit the educational edition's selection rules.
- Dialogue timing is measured at sentence and speaker boundaries. Words within long subtitle cues have proportional timing. The profile targets widescreen playback. A native portrait edit and interactive viewer scoring are later work.
- The versioned evidence plan, speaker-aware manifests, EDL-style shots and independently reproducible stage receipts provide the inputs for a future editing UI. Continue using editorial sign-off for new voices, game annotations and finished films.

## Reproduction

```sh
.venv/bin/python -m pytest -q
.venv/bin/btm produce --pgn fixtures/opera.pgn --config profiles/signature.json --max-usd 0
.venv/bin/btm produce --pgn fixtures/byrne-fischer.pgn --config profiles/signature.json --depth 13 --max-usd 0
.venv/bin/btm produce --pgn fixtures/capablanca-tartakower.pgn --config profiles/signature.json --depth 13 --max-usd 0
```

Production directories and caches are local generated assets. The following master digests identify the files reviewed in this workspace.

| Film | SHA-256 |
|---|---|
| Morphy’s Opera Game | `b1724dc7fe06b664d9464b7c8c823099439847202f4b182e6e6e9b40619082e7` |
| Donald Byrne–Bobby Fischer | `0c51fc4ef4954e14bedf29059b8b40829d12c7346d50fc3e4e7f7906c4ba4729` |
| José Raúl Capablanca–Saviely Tartakower | `ec4fcb6bfa11774aa57310cf978c5fdab102c8fc890b9df950b3ea655666ddd9` |
