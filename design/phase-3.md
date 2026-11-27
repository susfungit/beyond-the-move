# Phase 3 production guide

## Architecture

Edition 3 extends the educational pipeline at its two existing boundaries. The Coach supplies ranked decisions and legal continuations. The Director compiles verified investigations into speech-anchored shots. The encoder receives explicit roots, moves, labels, and time intervals. The six original roles retain their responsibilities. Four investigators share a small read-only Python tool interface.

```mermaid
flowchart LR
  PGN --> Coach[Chess Coach and Stockfish]
  Coach --> Story[Storytelling and position selection]
  Story --> Alex
  Story --> Sam
  Story --> Detective
  Story --> Explorer
  Alex & Sam & Detective & Explorer <--> Tools[Position tools and cached engine]
  Alex & Sam & Detective & Explorer --> Plan[Signature evidence and traces]
  Plan --> Editor[Commentary]
  Plan --> Director[Video Director]
  Editor --> Director --> Review[Quality Review]
  Review --> Speech[Per-speaker TTS and measured timeline]
  Speech --> Render[Pillow and FFmpeg]
  Render --> Audit[MP4 decode and production report]
```

## Produce a new game

From the repository root, using the environment and Stockfish installation described in the README:

```sh
.venv/bin/btm produce --pgn "/path/to/your game.pgn" --config profiles/signature.json --max-usd 0
```

The final line prints the production directory. Open `output/final_video.mp4` there. Pipe a single UTF-8 PGN to the same command with `--pgn -` to read standard input. Profiles are ordinary JSON files. Copy the demonstration profile to experiment. Use `--root` for a second editorial cut of the same game. Running the identical command reuses valid stage receipts. To review decisions first, add `--through signature`. To prepare narration, subtitles and timings without encoding the master, use `--through timeline`.

```sh
.venv/bin/btm preview --run production/phase3/opera-6b0acae615ba91fb --scene parallel-v19
```

Find available scene IDs in `content/storyboard.json`. Preview files live under `visuals/previews/`. Use `--rerun commentary` to regenerate an editorial stage. The renderer uses scene content and timing to identify reusable scene frame recipes. Speech is cached by voice identity, pronunciation-adjusted sentence and provider settings. Editing a sentence requires synthesizing that sentence for the affected voice.

## Configuration

| Option | Meaning |
|---|---|
| edition | 1 selects the archived format, 2 selects the educational format, 3 enables signature planning. |
| signature.parallel, max_splits | Enable and limit comparisons. Other eligible variations retain the single-board treatment. |
| signature.mode, focus | Choose synchronized or sequential lanes. Focus accepts actual, alternative, or both. |
| signature.dual, max_discussions, rounds | Enable analyst discussions. One round gives independent findings. A second permits peer review. |
| signature.personalities, voices | Assign forcing or positional preferences and distinct TTS voice identifiers to alex and sam. The top-level voice narrates the rest of the film. |
| signature.detective, max_cases, lookback | Revisit qualifying score losses within a bounded number of earlier half-moves. |
| signature.explorer | Investigate engine continuations and supplied PGN alternatives, including candidates needing a root search. |
| signature.strategic, max_maps, map_kinds | Limit diagram count and choose permitted map types. |
| signature.cinematic, sound | Enable chapter treatments and a quiet synthesized transition cue on selected scenes. |
| signature.categories | Select from opening understanding, tactical awareness, calculation, defensive thinking, strategic planning, endgame technique. |
| signature.tool_calls, engine_calls, depth | Bound requests and fresh searches per game investigation. History reads and cache hits consume tool calls. |
| signature.seconds, search_seconds | Overall investigation deadline and per-search time allocation, in seconds. |
| signature.agent_backend, tokens | Local uses verified deterministic choice policies. Provider allows a configured selector to choose an existing candidate under a conservative token reservation. |
| target_seconds | Editorial budget for optional scenes. Covering every half-move and playing the measured narration take precedence. |
| challenge_count, variation_count, education.evaluation_mode | Existing controls for educational segments, candidate lines and evaluation visibility. |
| --max-usd | Explicit command-line cap, default zero. Phase 3 uses a separate reservation ledger. |

The demonstration profile uses macOS Samantha, Daniel and Karen. On another machine, select three voice IDs installed for the local speech adapter, or configure a supported cloud voice family and the required credentials. An explicit budget is required for paid requests. The documented demos use local narration and local analysis throughout.

## Agent contracts and analytical evidence

The packaged `schemas/production-0.3.schema.json` describes configuration, analysis, signature storyboards and audio manifests. The game, script, timeline and report retain their compatible earlier schemas. Each analyst returns a position ID, candidate UCI, replayable PV, White-relative score, search depth, observation and evidence IDs. Input context includes an objective, the current position, at most four recent moves and relevant candidates. Alex ranks forcing ideas, Sam examines quieter moves and resources. For optional provider selection the independent role prompts constrain the output to a candidate ID. The Commentary role turns the admitted findings into speech. The Detective and Explorer use deterministic investigative policies. Their independent briefs are stored beside those for Alex and Sam.

The Detective selects its lens from the objective and position, checks a different legal decision, retrieves bounded earlier positions and records any same-square clue. A finite search establishes a possible consequence. Earlier context is reported with an explicit limitation on causation. For PGNs with variations the Explorer can search the annotated choice and credit its origin. Supplied prose is separately attributed as an annotator observation. The pipeline works with a bare score.

Call the shared interface as `tools.call("sam", "analyze_candidate_move", "p12", uci=uci, depth=depth)`. The return contains `value` and `evidence`. Available operations are declared in `agent_tools.py`. They cover position, bounded history, legal moves, evaluation, candidates, root searches, PVs, material and endpoint comparisons, square control, legal mobility, geometric defenders, king pressure, pawn and coordination maps, tactical witnesses, and bounded mate-in-one/two checks. Root searches use the game's full move history. The cache key includes engine configuration, root path, requested depth and choice. Failed and limited operations are traced once admitted. A shared local synthesis lock, timeout and single retry protect the macOS voice service when producing several films. The receipt records the depth Stockfish actually reached.

The Director budgets optional scenes, prefers significant choices, spaces discussions apart and limits actual-game previews to two half-moves. A nearer future challenge truncates the preview. Strategic maps distinguish legal destinations, geometric attacks and before/after observations. Mode and camera focus are structured instructions. The active speaker and every visual shot have measured anchors. The local TTS sentence boundaries drive captions and turn-taking. Short captions within a long sentence use proportional timing.

## Sequences

### Dual-commentator collaboration

```mermaid
sequenceDiagram
  participant O as Orchestrator
  participant A as Alex
  participant S as Sam
  participant T as Shared tools
  participant C as Commentary
  par Independent initial analysis
    O->>A: Position, forcing objective
    A->>T: Candidates and tactical witnesses
  and
    O->>S: Same root, strategic objective
    S->>T: Candidates and defensive resources
  end
  opt Peer review enabled
    A->>T: Check Sam's different candidate
    S->>T: Check Alex's different candidate
  end
  T-->>O: Scores, depths, evidence IDs
  O->>C: Findings, verdict and open questions
  C-->>O: Ordered speaker turns
```

### Chess Detective

```mermaid
sequenceDiagram
  participant D as Detective
  participant T as Tools
  participant V as Video Director
  D->>T: Retrieve decision and search a counterfactual
  D->>T: Request king, tactical or defensive evidence
  D->>T: Look back through relevant positions
  T-->>D: Recorded positions and verified line
  D->>V: Immediate consequence, earlier observations, limits
  V->>V: Rewind, compare, show alternative, restore
```

### Parallel Universes

```mermaid
sequenceDiagram
  participant E as Explorer
  participant T as Tools
  participant D as Director
  participant R as Renderer
  E->>T: Compare two paths from one root
  T-->>E: Endpoints and material difference
  E->>D: Verified choices and search depths
  D->>R: Two independent paths and focus instructions
  R->>R: Replay each lane and restore the entry position
```

### Tool execution

```mermaid
sequenceDiagram
  participant A as Investigator
  participant T as Tool gateway
  participant F as Stockfish
  A->>T: Role, allowed operation, game position, arguments
  T->>T: Validate permission, limits and root
  alt Existing analysis or disk hit
    T-->>A: Evidence ID and cached value
  else New search within budget
    T->>F: Bounded UCI request
    F-->>T: Depth, PV and score
    T-->>A: Validated value and trace
  else Limit reached
    T-->>A: Termination reason
  end
```

### Quality validation and correction

```mermaid
sequenceDiagram
  participant O as Orchestrator
  participant C as Commentary or Director
  participant Q as Quality Review
  O->>C: Produce candidate artifact
  C->>Q: Script or storyboard
  opt Recoverable validation failure
    Q-->>O: Responsible role and failed check
    O->>C: One local correction
    C->>Q: Revised artifact
  end
  alt Evidence and timelines valid
    Q-->>O: Continue to audio and rendering
  else Persistent failure
    Q-->>O: Record failure and stop
  end
```

### Full production

```mermaid
sequenceDiagram
  participant CLI
  participant O as Orchestrator
  participant I as Investigators
  participant V as Director and Review
  participant M as Speech and media
  CLI->>O: PGN, profile and spending cap
  O->>O: Validate game and analyze all plies
  O->>I: Selected positions, objectives, budgets
  I-->>O: Verified findings and traces
  O->>V: Narrative and commentary
  V-->>O: Checked shots, voices, position paths
  O->>M: Synthesize, measure and encode
  M-->>O: MP4, subtitles, transcript and timing
  O-->>CLI: Production directory and decode report
```

## Inspecting a production

| Path inside a run | Contents |
|---|---|
| analysis/signature.json | Authoritative investigations, comparison branches, discussions, maps and cited evidence. |
| content/narrative_plan.json | Theme, hook, turning points, pacing and resolution. |
| content/production_script.json | Spoken turns, display text, move coverage and speaker identity. |
| content/storyboard.json | Ordered shots, entries, exits, per-lane paths, evaluation policy and cue anchors. |
| audio/narration.json | Voice, speaker, measured samples and phrase marks per rendered beat. |
| content/timeline.json | Compiled scene, subtitle, speech and animation timing. |
| traces/agent_execution.json, traces/tool_execution.json | Decisions, requests, durations and termination outcomes. |
| traces/cost_forecast.json, traces/production_costs.json, output/api_usage.json | Preflight assumptions, investigator usage and metered ledger totals. |
| output/production_report.json | Coverage, decoded streams, synchronization, levels and editorial review status. |

Run `.venv/bin/python -m pytest -q` for the complete suite or `.venv/bin/python -m pytest -q tests/test_signature.py` for the new role, evidence and media contracts. The full suite includes real Stockfish plus FFmpeg and mock speech. See the implementation report for separately measured demonstration results.
