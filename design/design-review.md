# Beyond the Move proof of concept design

The first release of **Beyond the Move** should produce one film worth watching twice. On the first viewing, a beginner should be able to follow Morphy’s attack. On the second, they should be able to pause before the finish and explain which defender has to move. The proposed deliverable is a local Python command that turns one standard-chess PGN into an independently playable, narrated 1080p MP4. The first production uses the Opera Game. A second, unrelated game must pass through the same command before the pilot is accepted.

# Pilot scope and editorial brief

Target 8 minutes 30 seconds within a 7–10 minute window. Use one English narrator, a beginner-to-intermediate teaching style, a fixed White-at-bottom board, 30 fps, two short alternative lines, three six-second challenges, and a three-lesson close. Give every played half-move a visual cue and a spoken explanation. Routine replies can share a sentence, with separate cues for each move. Weight the extra time toward decisions a viewer can reason through.

The theme is the power of development, initiative and attacking an unprepared king. The score records Morphy playing White against the Duke of Brunswick and Count Isouard in consultation in Paris in 1858. Two published scores agree on 33 half-moves ending in 17.Rd8#. Use that common record. Omit the exact performance, venue, day and imagined dialogue. Archive the game score, citation and checksum when preparing the fixture. [Chessage game score](https://www.chessage.com/famous-games/opera-game) · [OptiChess game score](https://www.optichess.com/learn/opera-game/)

The production folder should contain the input and configuration, complete analysis, approved script, storyboard, measured timeline, narration WAV, transcript, SRT, chapters, MP4 and quality report. Proposed general defaults are intermediate audience, educational style, automatic duration, two short variations, selective evaluation, standard detail, one voice and music off. Challenge count defaults to the number of suitable positions up to three. The Opera preset requests exactly three. A pilot configuration requesting an unavailable mode receives a specific configuration error.

# Architecture and component interfaces

A local Python process runs stages in dependency order. Each stage reads immutable, versioned inputs and writes an inspectable result. The chess model owns the board. The editorial model selects and explains evidence. The media pipeline owns time. This lets an editor replace one sentence or voice while preserving the expensive analysis.

```mermaid
flowchart LR
  PGN[PGN and settings] --> G[Validated game tree]
  G --> A[Stockfish and position facts]
  A --> E[Ranked decisions and branches]
  E --> L[Narrative and commentary]
  L --> Q[Claim and coverage checks]
  Q --> S[Storyboard]
  S --> T[TTS clips and cue marks]
  T --> C[Timeline compiler]
  S --> C
  G --> R[Board compositor]
  C --> R
  C --> M[Audio mix and captions]
  R --> F[FFmpeg master]
  M --> F
  F --> V[Decode checks and editorial review]
```

| Boundary and proposed Python interface | Responsibility and failure behavior |
|---|---|
| `parse_pgn(text, game_index) → Game` | Accept a file or stdin. Parse headers, setup FEN, comments, NAGs, clocks and nested variations. Preserve raw PGN. Require explicit selection for a multi-game file. Reject parser errors, malformed trailing moves, invalid setup, illegal branches and contradictory terminal results with location. Support unfinished games and decisive results by resignation. |
| `analyze(game, engine_spec) → Analysis` | Use python-chess for replay and UCI communication. Return one row per played ply and one evaluation per distinct required position in game context. Include root candidates, played score, depth and engine provenance. Retry an interrupted engine search from its checkpoint. |
| `extract_facts(board, move, candidates) → Evidence[]` | Calculate material by piece and color, development, castling, open files, attacks, pins to the king and forcing events. Each fact has a position, predicate, witness squares and source. A geometric attack can exist even if a legal capture cannot. |
| `rank_decisions(rows, facts, profile) → RankedPly[]` | Assign a score and reasons to every ply. Select diverse teachable decisions within the duration budget. |
| `select_lines(game, decisions, budget) → Variation[]` | Consider engine candidates, supplied variations and explicit teaching questions. Search the proposed first move, replay each reply from its exact origin and retain a short line that demonstrates the lesson. |
| `LLM.generate(schema, evidence, profile) → StructuredResult` | One adapter for structured narrative, then a second call for beat-level prose. Include model, prompt revision and usage. The script refers to evidence IDs and approved moves. Handle refusal, invalid JSON and timeout per stage. |
| `verify(content, game, analysis) → Check[]` | Resolve IDs, test factual predicates, replay variations, check result, perspective, coverage and chronology. Return the failing beat and reason for a bounded rewrite. Human review resolves interpretive language. |
| `plan_scenes(beats, lines, style) → Storyboard` | Set entry and exit positions, chapter, speaker beats, visual anchors, evaluation policy and branch returns. A scene may contain several beats. |
| `TTS.synthesize(spoken_text, voice, marks) → Clip` | Produce real speech and available mark offsets. Normalize to 48 kHz PCM and record sample count. Cache by voice, model, text, pronunciation dictionary and settings. |
| `compile_timeline(storyboard, clips, fps) → Timeline` | Resolve phrase marks, pauses, caption intervals, frame numbers and chapter boundaries against actual audio. Reject missing anchors and overlaps. |
| `render_scene(scene, timeline, game, assets) → VideoClip` | Render replayed states and overlays to frames. Keep start and end board snapshots for QA. |
| `master(clips, timeline, tracks) → Outputs` | Mix audio, encode H.264/AAC, export captions and chapters, probe and decode the finished file. Set a review status with concrete failures. |
| `produce(input, config, through, resume) → Report` | Preflight dependencies, show spend estimate, checkpoint, cancel and resume. Report elapsed times, usage, cost, scene and line counts, move coverage and outstanding checks. |

# Analysis and commentary decisions

1. Number mainline positions from p0 at the supplied start. Store the path as UCI moves from that start, plus canonical six-field FEN. Number actual plies independently from the PGN fullmove counter so Black-to-move setups work. Reconstruct the move stack for repetition and draw logic.
2. Propose Stockfish depth 18, MultiPV 3, one thread and 128 MiB hash for the pilot. Recheck selected decisions at depth 22. Record actual depth, executable and NNUE hashes, options, root restrictions and search rules. Cache by starting state, history, options and engine identity. Clear search state across independent cacheable requests for repeatability.
3. Compute before and after evaluations from White’s perspective. Search the played move at the same root and limit if absent from the candidates. For comparable centipawn scores, loss is max(0, mover sign × (best − played)). Record raw scores even if independent searches reverse their order. At terminal positions record the rules result. Keep mate winner and distance explicit. Never subtract mate distances from pawn scores. Re-search unstable or bounded evaluations before featuring them. [python-chess engine API](https://python-chess.readthedocs.io/en/latest/engine.html)
4. Start with proposed loss bands of 50, 120 and 250 centipawns for editorial review of inaccuracies, mistakes and blunders. A best move matches the stable top candidate, a forced move has exactly one legal reply. Keep these quality labels separate from tactical tags. Treat a lost forced mate or a changed mating side separately. Finite searches support an engine preference at the recorded depth. Use exhaustive legal replies for a short forced-mate or unique-solution claim. Opening theory requires a cited repertoire or reference.
5. Proposed importance score is a weighted sum of signals scaled to 0–1. Use 30% change in evaluation or mate state, 20% separation between viable choices, 20% forcing tactics or material commitment, 15% strategic transformation and 15% relevance to the teaching theme. Store reasons. A sound sacrifice can score highly with zero evaluation loss. Revisit adjacent high scores that teach the same idea. Select lines by instructional contrast, typically two to four plies, with a visible return to the exact fork.
6. First generate a game-wide outline using the completed analysis. Then generate move explanations against a restricted vocabulary of tested facts and cited history. A separate semantic review checks that every factual clause matches its evidence, including negation, move order and side. Prefer deterministic wording for captures, score direction and mate. A valid evidence ID alone cannot establish that prose is true. Flag ambiguous claims for editing, drop unsupported tactical motifs, and qualify strategic intentions as plausible plans. The coach, writer and director are logical responsibilities within ordinary calls.

# Workflow and review

The proposed CLI accepts a file or text piped to stdin. A default run stops at the script and storyboard for inexpensive edits. A preview command renders any selected scene. Approval of a full render applies to a specific content digest. An explicit automatic mode can advance within an authorized spend ceiling. Publishing is a later, separate user action.

```mermaid
sequenceDiagram
  actor Editor
  participant CLI
  participant Chess
  participant LLM
  participant Files
  Editor->>CLI: Analyze PGN and estimate cost
  CLI->>Chess: Validate tree and analyze all plies
  Chess-->>Files: Game, evidence and branches
  CLI->>LLM: Request outline and grounded beats within budget
  LLM-->>CLI: Claims and source references
  CLI->>Chess: Verify claims and branch paths
  alt Failed claim
    CLI->>LLM: Rewrite identified beat within retry budget
  end
  CLI-->>Editor: Script, coverage report and untimed storyboard
```

```mermaid
sequenceDiagram
  actor Editor
  participant CLI
  participant Voice
  participant Media
  Editor->>CLI: Preview selected scene
  CLI->>Voice: Synthesize approved beats
  Voice-->>CLI: PCM clips and phrase marks
  CLI->>Media: Resolve cues and render preview
  Media-->>Editor: Playable preview
  Editor->>CLI: Approve master render
  CLI->>Voice: Synthesize remaining uncached beats
  CLI->>Media: Compile measured timeline and encode master
  Media-->>CLI: MP4, subtitles and probe results
  CLI-->>Editor: Final film and review report
```

# Technology choices and repository

Use a Python CLI, Pydantic models checked against JSON Schema Draft 2020-12, python-chess and a separately installed Stockfish executable. Implement one configurable text adapter and one voice adapter first. Gemini text generation and Google Cloud Neural2 are the proposed initial cloud pair, subject to a voice audition and spend approval. Provider protocols also permit local endpoints. Keep keys in environment variables or the provider credential chain. Store model identifiers and sanitized settings only.

Use licensed SVG pieces rasterized once at render resolution, Pillow for frame composition and FFmpeg for encoding, mixing and loudness measurement. Interpolate piece positions from the legal transition, draw highlights beneath pieces and composite captions in a reserved strip. Pipe frames to the encoder and cache quiet board layers. This keeps one runtime and a frame-addressable renderer for the features in this pilot. Remotion would earn its Node/browser dependency when the project needs more elaborate compositions or a browser-based editing workflow. FastAPI, Streamlit, React, SQL storage and MCP can wait for actual users of those interfaces. [FFmpeg filters](https://ffmpeg.org/ffmpeg-filters.html)

Proposed repository after approval. Generated productions and provider caches are ignored by version control.

```text
beyond-the-move/
  pyproject.toml                  # CLI entry point and locked environment alongside
  src/beyond_the_move/
    cli.py  pipeline.py  models.py
    chess/                        # ingest, engine, facts, importance, variations
    editorial/                    # narrative, commentary, verification, storyboard
    providers/                    # LLM and TTS protocols and initial adapters
    media/                        # pronunciation, timing, board, mix, subtitles, export
    quality/                      # chess, content and media checks
  schemas/                        # versioned contracts
  presets/                        # opera and general production settings
  assets/                         # pieces, fonts, attribution and voice dictionary
  fixtures/                       # sourced Opera score and independent test games
  tests/                          # chess rules, contracts, timing, render and end to end
  production/<run>/
    input/  analysis/  content/  audio/  visuals/  output/
    manifest.json                 # dependency hashes, stage receipts and approvals
  cache/                          # content-addressed analysis and narration
```

# Artifact contracts and regeneration

The accompanying production-0.1.schema.json defines nine tagged JSON document types. Every artifact carries schema_version, kind and game_id. Each stage validates its input, writes to a temporary path, and atomically commits only a checked artifact. A per-run writer lock prevents competing updates. The manifest pins the inputs, code version, assets, schema version, providers and content digest of each result. Keep old approved artifacts accessible when a retry fails.

| Contract | Content | Invariant beyond the JSON type |
|---|---|---|
| configuration | Audience, duration, engine settings, provider identity, voice, spend cap and feature counts | Adapter capabilities, ranges and credentials checked before paid work |
| game | Source digest, PGN headers, positions, actual plies, original annotated tree path and sources | Replaying each path gives the stored FEN and SAN |
| analysis | Engine identity, ply rows, scores, candidate PVs, evidence, importance and branch lines | All candidates start at the same parent as the played move and each PV begins with its candidate |
| narrative | Theme, chapters, turning points and lessons | Every turning point and lesson resolves to evidence |
| commentary | Spoken and display text, speakers, covered plies, typed claims and references | Mainline coverage is complete and referenced claims support the words |
| storyboard | Ordered scenes, entry/exit positions, anchored events, labels and pauses | Every move has a lane and origin, and side lines restore the mainline cursor |
| audio | Per-beat WAV path, sample count and phrase marks | Decoded samples agree with metadata and all referenced marks exist |
| timeline | Scene frame ranges, event frames, audio starts and caption sample intervals | Intervals are half-open, monotonically scheduled per lane, and within the master |
| report | Checks, coverage, costs, counts, timings, output digests and review status | A failed mandatory check prevents approval |

Store the normalized JSON game beside the original annotated PGN for lossless annotation and clock preservation. A branch position is identified by its origin and path. Evidence references can identify board facts, searched lines or source records. Named event anchors resolve to beat marks, including reserved start/end marks. A chronological evaluation graph and critical-moment list can be projected directly from the analysis rows. An editor can change a line selection, sentence, voice or color theme independently. Recompute affected descendants. A changed beat duration shifts downstream timecodes, while unchanged scene-local clips remain reusable.

# Voice, synchronization and visual identity

Set the board on a charcoal field with ivory and muted blue squares. Use an explicit “Game” label and solid move trail for recorded play. A variation gets an amber border, dashed arrow and “What if?” label. Use red for threats, green for a recommended action and a verb alongside the arrow when needed. Use a restrained serif for the opening title and a clear sans serif for coordinates, player names, move history and captions. Keep player ratings blank when unavailable. Put material in a compact side rail. Show at most two relevant marks at once. Place “Every move has a story” on the opening or closing card.

Keep the camera fixed through long castling, captures and the final mate. Animate both castling pieces together, remove an en passant victim from its actual square and replace a promoting pawn with the chosen piece on arrival. Use a short ease-in/out for moves and a longer hold after a tactical reveal. Reserve the lower caption band independently of board geometry and inspect it at phone size.

Generate speech in sentence or clause groups with explicit marks for the spoken move, tactical square and reveal. Derive the spoken form from the legal board transition, including disambiguation, promotion, castling, check and mate. Keep SAN in the move rail. For example, speak “queen to B eight, check” while showing Qb8+. A pronunciation dictionary handles names. Audition the final three moves for emphasis and intelligibility before synthesizing the rest.

Use actual PCM sample counts as the master clock. If a provider lacks usable phrase marks, synthesize short clause clips with the key word at a known boundary or align longer natural utterances to their transcript and review low-confidence anchors. Quantize absolute offsets once to the nearest frame. At 48 kHz and 30 fps one frame is 1,600 samples. Model challenge silence explicitly. Hide the move list’s next entry, captions containing answers, arrows and evaluation until the reveal cue. Derive SRT and chapters from the same final timeline. Encode one continuous audio master to avoid per-scene AAC priming gaps. Propose −16 LUFS integrated ±1 LU and a true peak ceiling of −1 dBTP. Keep move sounds on a separate quiet track.

# Opera Game sample storyboard

Times are editorial allocations for a proposed 8:30 cut. The compiler assigns release timestamps after speech synthesis. Every range in the game column includes White’s and Black’s replies through the indicated endpoint.

| Target | Actual game coverage | What the viewer sees and hears |
|---|---|---|
| 0:00–0:30 | Labeled preview, then reset to p0 | Show the position after 15...Nxd7 with the answer hidden. Ask which defender keeps White’s rook out. Introduce the players, Paris and 1858. |
| 0:30–2:00 | 1.e4 through 5...dxe5 | Show both sides contesting the center. Freeze after 4.dxe5 for a short alternative beginning 4...dxe5 5.Qxd8+ Kxd8 6.Nxe5. Explain the disappearance of Black’s castling rights. Restore the fork and show 4...Bxf3 and both recaptures. |
| 2:00–3:30 | 6.Bc4 through 8...c6 | Challenge 1 after 6...Nf6. Where can the queen attack b7 and support pressure on f7? Reveal 7.Qb3. After 7...Qe7, explore 8.Qxb7 Qb4+ as an alternative to 8.Nc3. Return and explain why developing a new piece is attractive. |
| 3:30–4:55 | 9.Bg5 through 11...Nbd7 | Challenge 2 after 9...b5. Can White meet the attack on the bishop with a capture by a different piece? Show 10.Nxb5, the reply, and the bishop arriving on b5 with check. Recount material, then show why the knight interposes on d7. |
| 4:55–6:30 | 12.O-O-O through 14...Qe6 | Animate both castling pieces. Trace the d-file to the pinned knight. Show each rook capture separately, then the second white rook arriving on d1. Explain the queen move and the changed status of the f6 knight. |
| 6:30–7:48 | 15.Bxd7+ through 17.Rd8# | Show the recapture. Challenge 3 asks how to draw the d7 knight away. Hold six seconds. Reveal the queen offer, then the knight capture. Land the rook, hold the final board, trace the bishop’s protection of d8. |
| 7:48–8:30 | Final board and labeled stills | Revisit three decisions. Develop with a threat when possible. Put a rook on a file where it can act. Before sacrificing, calculate what happens when the defender accepts. Invite viewers to recall how many of the three questions they solved. |

The two side lines are proposed editorial examples. During implementation, replay them, run the selected engine at their roots, and check that the spoken consequence still fits. A relevant defensive resource or tempting capture can earn screen time even if it falls outside the top three. [Annotated Opera Game score and lines](https://www.chessage.com/famous-games/opera-game)

# Sample narration

**Hook, over the position before White’s sixteenth move.** “White’s rook has a clear run almost to the back rank. Almost. There’s a knight on d7, and Black would very much like it to stay there. Keep an eye on that knight. We’ll come back to it.”

**On queenside castling.** “Watch the rook in the corner. When Morphy castles, his king moves to c1, and that rook lands on d1. Look straight up the file. The knight on d7 now has a rook in front of it and a bishop pinning it to its king. Black brings a rook to d8 to defend it.”

**Challenge and finish.** “Here’s that knight again. White’s rook wants d8. What could tempt the knight off the file? Pause here if you’d like more time.” [Hold.] “Queen to b8, check. That’s quite an invitation. The knight takes the queen, and d7 is empty. Now the rook goes all the way to d8. Checkmate. Could the king take the rook? Follow the diagonal back to g5. The bishop that Morphy developed on move nine is still doing its job.”

**Closing lesson.** “Next time you castle, look at the rook as well as the king. Which file did you just give it, and what can it do there?”

# Implementation milestones and tests

| Milestone after design approval | Working deliverable | Exit test |
|---|---|---|
| 1. Game and evidence | File/stdin ingestion, replay, both colors’ scores, ranked moments, verified candidate lines | Opera fixture has 33 plies and 34 mainline states. Compare selected board positions to independent references. A Black-to-move custom FEN, malformed PGN, annotations and nested variations exercise separate paths. |
| 2. Script and storyboard | Game-wide narrative, fact-linked narration, three challenge holds, two alternative scenes and editable JSON | Cover each actual ply once in the chronological game presentation. Inject a flipped side, invented history, broken evidence link, illegal PV and wrong branch return. Each must fail the relevant check. |
| 3. Playable scene preview | Licensed board pieces, one voice, cues, captions, material and restrained overlays | Preview a castling scene and the finale. Listen to names and notation, inspect phone-sized playback and check cue timing before committing to the full narration. |
| 4. Complete Opera master | All scenes, mix, final MP4, subtitles, transcript, chapters and QA report | Decode the full video and audio. Inspect the complete film, including the three puzzle holds, branch returns and final mate. |
| 5. Second game and recovery | Same command on an unrelated PGN, documented setup and regeneration | Use a game ending by resignation or draw. Interrupt after TTS, resume, edit one beat and confirm unaffected engine and audio cache hits. Omit missing ratings and clocks gracefully. |

Unit tests cover SAN/UCI round trips, both castling directions, en passant, underpromotion, repetition history, forced legal moves, terminal scores, mate transitions and mirrored evaluation loss. Integration tests use a pinned engine and deterministic provider fixtures. Compare semantic outcomes and legal PVs across environments. Keep exact output hashes for replay with identical assets and cached provider responses. Provider contract tests exercise missing marks, bad audio, refusal, timeout, rate limits and an exhausted spend cap. Probe metadata, then decode the complete final file. Compare end-of-animation piece placements to independently replayed boards and verify subtitle intervals and reveal frames.

Proposed reproduction commands are `btm produce --pgn fixtures/opera.pgn --preset opera --through storyboard`, `btm preview --run production/opera --scene finale` and `btm render --run production/opera --approve`. A single `btm produce --pgn other.pgn --auto --max-usd 1` would run the general preset with an explicit ceiling. Supply exact dependency locks, Stockfish/NNUE identifiers, asset licenses and local setup instructions when those commands exist.

# Operating costs and failure risks

For a planning example, assume 30,000 input tokens, 8,000 billable output tokens including reasoning and 7,000 synthesized characters. At $0.30 and $2.50 per million tokens respectively, text costs $0.029. At $16 per million characters, Neural2 speech costs $0.112. That gives **about $0.14 for one clean pass**, or roughly $0.42 for three complete attempts at those volumes. This excludes free tiers, taxes, workstation time, electricity, storage and editorial labor. Actual usage depends on the selected voice, model, retries and script length. Read the active rate card before the run, reserve the worst-case request cost against the approved cap, then reconcile provider usage. Local engine and encoding time will be measured on the target machine. [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing) · [Google Cloud speech pricing](https://cloud.google.com/text-to-speech/pricing)

| Risk | Control and review evidence |
|---|---|
| A fluent sentence claims too much | Typed evidence and legal witnesses for concrete claims, source records for history, focused rewrites and a chess-literate script review |
| Engine labels change with search depth | Higher-depth recheck of critical roots, conservative language for near ties, explicit mate and terminal handling |
| Commentary crowds an eight-minute cut | Budget roughly 950–1,100 spoken words and test actual pacing. Trim repetitions and long branches first. Preserve explanations and thinking time. |
| Narrator and board drift apart | Mark-based alignment, absolute sample clock, sample-to-frame checks and listening review at the opening, both branches and ending |
| Wrong board after an alternative or special move | Separate branch cursor with exact restore target, replay tests and endpoint image checks |
| Expensive or interrupted jobs | Per-stage checkpoints, atomic writes, per-request budget guard, bounded retries, resumable manifests and usable partial exports |
| Visual or audio quality varies by machine | Pin fonts, piece assets, encoder settings and engine data. Render a representative scene and decode the actual master. Inventory licenses and attribution for every distributed asset. |
| A long second game exceeds the requested duration | Detect infeasible speech and hold budgets before synthesis. Offer a longer cut or shorter prose. Require complete move coverage. |

# Extension points across the product vision

| Future feature | Contract to preserve now | Later addition |
|---|---|---|
| Parallel Universes and Chess Detective | Named board lanes, position paths, entry/exit states and reversible scene transitions | Two simultaneous viewports, rewinds and linked earlier weaknesses |
| Alex and Sam, coach/student, localization | Speaker IDs, locale-free evidence, per-speaker clips and cue-based timing | Dialogue authoring, additional voices, language-specific pronunciation and rebuilt timelines |
| Beat the Grandmaster, evaluation reveals and graph | Question/reveal anchors, visibility rules, timeline of White-perspective scores | Reusable puzzle library, alternate formats and progressive graphs |
| Visualize the Invisible and strategic motifs | Position-scoped predicates and overlay events | Heatmaps, mobility layers, pawn structure, defender relationships and tablebase evidence |
| Chess Time Machine | Source-backed evidence and independent game/position IDs | Curated historical index and verified cross-game references |
| Shorts, companion website and publishing assets | Reusable game tree, verified script, semantic scene plan and final chapter times | Fresh vertical compositions, interactive replay, thumbnails, metadata and user-approved publishing |
| Production UI, batch, API and optional MCP | Typed Python interfaces, validated files and resumable stage receipts | Editing UI and service adapters when needed |

Sequence subsequent releases around educational variety first, richer signature scenes second, production tooling third and the learning ecosystem fourth. Promote a feature only when an example film demonstrates what a viewer gains from it.

# Acceptance and approval

- **Input and chess.** A PGN file and the same pasted text produce equivalent game trees. Opera has 33/33 actual plies analyzed, animated and substantively explained, with evidence for each and all 34 positions accounted for, including the terminal mate. Both sides’ moves, material and clocks agree with replay. Two or more meaningful alternative lines are searched, legal, labeled on screen and return to the right parent. Unavailable metadata stays absent.
- **Teaching.** A chess-literate reviewer signs off on claims, chronology, context, pronunciation and three to five practical lessons. Each of the three viewer challenges includes an unspoiled prompt, a five-to-ten-second thinking interval and an explained answer. A beginner reviewer can explain why moving the d7 knight makes the final rook move possible.
- **Picture and sound.** Deliver a standalone 1920×1080, 16:9 H.264/yuv420p MP4 with 48 kHz AAC, 30 fps and 7–10 minute runtime for Opera. Full decode succeeds. Every animated endpoint matches the replay, with both castling pieces and the final mating board inspected. Move and highlight cue quantization stays within one frame of approved audio anchors. Human spot checks put the visual cue within 150 ms of the intended spoken phrase. Final audio and video streams end within one frame after accounting for encoder delay. SRT cues fit the film, use at most two readable lines, and reveal answers on time. The measured mix meets the proposed loudness and peak targets.
- **Operation.** Document one clean local run and one cached rerender. A second PGN completes without code changes. A missing provider produces a specific stage failure and preserves usable prior work. The report records checks, timing, cost and coverage, and a failed mandatory check blocks release.
- **Approval requested.** Approve the CLI-first scope, the Opera pilot brief, the single-board branch treatment and the file contracts. The proposed LLM and voice are replaceable. A suggested initial paid ceiling is US$1 for the Opera pilot, subject to explicit authorization. Approving the architecture alone authorizes no paid calls. Final voice selection can follow a short audition.
