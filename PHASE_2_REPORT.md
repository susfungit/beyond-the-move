# Beyond the Move · Phase 2 implementation report

## Delivered films

All three films were rendered locally using the reference text provider, the installed Samantha voice and a zero-dollar API cap. Each MP4 contains H.264 video at 1920 × 1080, 30 fps, 48 kHz AAC narration and burned-in captions. Each output folder also contains the SRT, transcript, chapters, media probe, usage receipt and quality report.

| Production | Duration | Played plies explained | Challenges | Independent alternatives | Lessons | Scenes | Caption cues |
|---|---:|---:|---:|---:|---:|---:|---:|
| [Morphy’s Opera Game](production/phase2/opera-6b0acae615ba91fb/output/final_video.mp4) | 8:23.63 | 33/33 | 3 | 2 | 3 | 72 | 167 |
| [Réti–Tartakower, Vienna 1910](production/phase2/game-7049fba5151ec9de/output/final_video.mp4) | 6:13.93 | 21/21 | 3 | 2 | 3 | 61 | 122 |
| [Six-ply regression fixture](production/phase2/game-158a852f60259308/output/final_video.mp4) | 2:20.30 | 6/6 | 2 | 0 | 3 | 24 | 46 |

Opera’s three questions ask for a recommendation at move four, a tactic at move eleven and a forced mate in two at move sixteen. The animation shows 16.Qb8+ Nxb8 17.Rd8#, restores the original position, then resumes the actual score. The two independent alternatives are recommendations for Black. Réti’s film includes a defensive resource, a short mating exercise and two inferior continuations that illustrate what goes wrong. The six-ply drawing fixture produced no alternative meeting the selector’s criteria. The Réti fixture follows the published score through 11.Bd8#. [Score reference](https://www.chessage.com/famous-games/reti-tartakower-1910) · [Comparison score](https://www.chessranger.com/learn/games/reti-tartakower)

## Phase 1 audit

The review covered the supplied master specification, the existing design, status, project files, six role briefs, CLI, provider adapters, JSON contracts, analysis, compositor, tests and saved productions. There was no project or workspace-root AGENTS.md at the start. All 31 baseline tests passed. Both archived independent PGNs had complete productions. Their films decoded through the end at 7:41.77 and 1:36.17. The archived Gemini response and reviewed edits also passed the updated pipeline through storyboard review in a separate output root.

The audit found a hard-coded countdown and a panel that attributed hypothetical moves to the real player. Both were fixed in the shared compositor. The final encoded frames distinguish actual play, questions and analytical continuations. The updated countdown follows the configured duration and uses the singular at one second.

## Implementation and role changes

| Area | Change |
|---|---|
| Chess Coach and search | Every ply receives a bounded importance score with reasons. Signals include evaluation swing, missed forcing moves, sacrifices observable in the game or engine line, legal forced replies, defensive candidate gaps, changes in checking tempo, open files, pawn structure, castling and mating lines. |
| Challenge selection | Six supported policies cover best move, tactical continuation, short forced mate, defense, an existing checking threat and prediction. Each has a position, question, difficulty, candidates, accepted answers, searched continuation and explanation. The director hides the answer for the configured countdown. |
| Storytelling and Commentary | An importance-ranked set of turning points and three position-linked lessons shape the script. Routine explanations are shortened. A selected diagram has a corresponding spoken sentence. Commentary uses the existing interchangeable text adapter. A verified local script is available if the provider returns unusable wording. |
| Video Director | Explicit actual, solution and hypothetical lanes, branch labels, search-backed variation depth, before-position insets, chronologically restored game positions and importance-dependent holds. Five evaluation policies control score display. The summary can reveal the complete game history. |
| Visual evidence | Board reconstruction supports attacks, defensive relationships, highlighted squares/pieces, moves, pins, forks, skewers, discoveries, king checks, pawn structure, activity, central control and material. Witnesses identify geometry, legal moves, placement or transitions. The film shows one selected teaching diagram at a time. |
| Quality Review and orchestration | Review replays candidate and scene paths, verifies challenge answers, countdown duration, line restoration, diagrams, lesson positions, root comparisons and White-relative history. A rejected draft or storyboard gets one bounded correction attempt. Production resumes from versioned, content-addressed receipts. |
| Media and audio | Blue and amber lanes carry explicit text labels. The rail shows the most relevant diagram or score, and captions use a dedicated band. Movement, overlay reveals and captions use measured narration samples. Existing speech levels, licensed piece glyphs and FFmpeg encode/decode stages were retained. |

The architecture builds on the existing Python CLI without introducing additional services. Stable Phase 1 artifacts keep their schema. The 0.2 contracts add the educational plan, storyboard, narrative and resolved configuration. Role policies execute in process and the commentary role can use the LLM adapter. The Phase 2 selectors use verified positions and engine rows for every PGN. The existing Opera coach notes remain available as editorial input. [Architecture and configuration](design/phase-2.md)

## Verification and reproducibility

**55 tests passed** with real Stockfish available, including both editions of the end-to-end test. Tests cover all six quiz policies, five visibility modes, changes in importance thresholds, checkmate verification, tactical witnesses, pinned geometric attacks, invalid branch comparisons, schema rejection, hidden future scores, timing, provider mocks, failure routing and resumed rendering.

| Film | Frames fully decoded | Integrated loudness | True peak | Audio/video duration difference |
|---|---:|---:|---:|---:|
| Opera | 15,109 | −16.0 LUFS | −1.5 dBTP | 0.000000 s |
| Réti | 11,218 | −16.1 LUFS | −1.5 dBTP | 0.000000 s |
| Six-ply fixture | 4,209 | −15.9 LUFS | −1.5 dBTP | 0.000000 s |

The recorded SHA-256 matched each delivered file. Sampled final encoded frames showed the hidden-answer countdown, solution, recommended alternative, position-specific tactical arrow, lesson reference and closing graph. Repeating all three production commands reused cached stages. Each report records complete move coverage and leaves editorial sign-off open. [Opera quality report](production/phase2/opera-6b0acae615ba91fb/output/production_report.json) · [Réti quality report](production/phase2/game-7049fba5151ec9de/output/production_report.json)

Run these from the project directory with the installed engine, FFmpeg and local voice available.

```sh
.venv/bin/python -m pytest -q
.venv/bin/btm produce --pgn fixtures/opera.pgn --max-usd 0
.venv/bin/btm produce --pgn fixtures/reti-tartakower.pgn --evaluation after_challenge --max-usd 0
.venv/bin/btm produce --pgn fixtures/second.pgn --depth 9 --evaluation always --max-usd 0
```

## Costs

Phase 2 issued **zero paid requests**, used **zero cloud tokens or TTS units**, and incurred **US$0 incremental API cost**. The previous pilot allowance was not used. A planning estimate using the adapter’s configured rates gives approximately **$0.092 for Opera** and **$0.067 for Réti** if their current scripts were synthesized with Neural2 and one Gemini 3.1 Flash-Lite draft was requested per game. The calculation uses roughly 5.25 KB and 3.74 KB of distinct spoken phrases respectively at $0.000016 per byte reserved, plus approximately $0.008 and $0.007 for one budgeted draft. Revised scripts, retries, provider rate changes, caching and credits can change the total. These are hypothetical estimates. [Opera usage receipt](production/phase2/opera-6b0acae615ba91fb/output/api_usage.json)

## Files and artifacts

- New educational modules in `src/beyond_the_move` include `educational.py`, `relationships.py`, `agents/education.py` and `broadcast.py`. The new contract is `schemas/production-0.2.schema.json`.
- Updated modules include `chesswork.py`, `cli.py`, `pipeline.py`, `storage.py`, `media.py`, the story, commentary, director and review implementations, and all six role prompts.
- Added the Réti PGN, `profiles/education.json`, `tests/test_phase2.py`, `AGENTS.md`, `design/phase-2.md` and this report. Extended `tests/test_end_to_end.py`, `README.md` and `IMPLEMENTATION_STATUS.md`.
- Each production includes its verified positions, script, timed event list, speech clips, rendered film and checks. [Opera educational plan](production/phase2/opera-6b0acae615ba91fb/content/education.json) · [Opera storyboard](production/phase2/opera-6b0acae615ba91fb/content/storyboard.json) · [Opera subtitles](production/phase2/opera-6b0acae615ba91fb/output/subtitles.srt)

## Limitations and Phase 3 readiness

- Importance, tactical difficulty and sacrifice classification are educational heuristics. The defensive and initiative signals cover specific observable changes. The threat-identification quiz currently covers checks. Central control and pawn overlays illustrate selected squares and doubled pawns. Broader threat inference and exhaustive position classification remain open.
- Stockfish rankings depend on engine build and depth. Near-tie answers come from searched candidates. Exhaustive mating-quiz verification supports mate in one and two. Ordinary analytical lines illustrate one continuation. A difficult non-best move may merit an editor’s attention even if the selector ranks it lower.
- Local narration is synthetic. Reused instructions or move names may still sound repetitive, especially when a quiz solution overlaps the actual game. The renderer uses sentence timing and proportional subdivisions within long sentences. Stream alignment does not assess prosody or word-level sync. Full human listening, teaching-quality assessment and mobile-device review remain outstanding.
- Diagram references and typed claims are mechanically checked. Free-form LLM language still requires semantic review. A repeated deterministic planning error stops production for diagnosis. Phase 2 cloud delivery was not exercised against live paid services.
- The lanes, speaker IDs, position references, cue anchors and checked schema provide integration points for future split-screen, dual commentators and retrospective teaching scenes. This release exercises the single-board educational workflow. No Phase 3 or publishing operation was performed.
