# Implementation status

## Phase 3 signature edition

The existing CLI produces split-board comparisons, verified two-voice exchanges, retrospective investigations and strategic diagrams. Investigators use local deterministic policies by default. Alex and Sam can optionally use a token- and cost-limited candidate selector. The [implementation report](PHASE_3_REPORT.md) lists measured results and editorial limitations. The [production guide](design/phase-3.md) describes configuration, evidence and reproducible commands.

## Archived Phase 2 educational edition

The CLI renders educational films from general PGNs with per-ply teaching scores, verified diagram witnesses, adaptive timing, labeled single-board variations, automated viewer questions, selective engine reveals, progressive evaluation history and three position-linked lesson cards. The packaged schemas, six role briefs, media renderer and review checks support both editions.

The [Phase 2 implementation report](PHASE_2_REPORT.md) records the actual films, verification results, costs and remaining limitations. [Configuration and contracts](design/phase-2.md) describe the current CLI. A human editor still needs to assess coaching quality and voice delivery. Split-screen, dual narration, historical retrieval and publishing remain future work.

## Archived Phase 1 implementation status

## Delivered and exercised

The primary artifact is [the 7:41.77 Opera Game film](production/pilot/opera-6b0acae615ba91fb/output/final_video.mp4). The film uses a live Gemini draft, a revision-bound script review and offline macOS Samantha narration. The archived response makes this exact editorial cut replayable without a new model call. A second independent PGN produced a [1:36.17 narrated film](production/game-158a852f60259308/output/final_video.mp4) with the same application.

| Acceptance item | Observed pilot result |
|---|---|
| Game and analysis | All 33 actual plies and 34 mainline positions accounted for, including terminal checkmate. Stockfish 19, depth 18, MultiPV 3. Selected alternative roots reanalyzed at depth 22. |
| Alternative lines | After 4.dxe5, the line 4...dxe5 5.Qxd8+ Kxd8 6.Nxe5. After 7...Qe7, the line 8.Qxb7 Qb4+ 9.Qxb4 Bxb4+. Both replayed and restored to their origins. |
| Content | 51 scenes, 33 explained and animated actual moves, two labeled alternative sequences, three six-second challenge holds and three concluding lessons. The script edits remove overclaims from the live draft. |
| Media | Full decode of 13,853 H.264 frames, 1920×1080, yuv420p, 30 fps. AAC at 48 kHz. FFprobe reports matching 461.766667-second video and audio streams. |
| Sound and captions | −16.1 LUFS integrated and −1.5 dBTP decoded. 160 caption cues. Measured sentence audio drives moves, highlights, captions and chapter times. |
| Verification | 28 tests passed, including provider mocks and a real-engine/real-encoder integration. Sampled frames from the exported MP4 showed the actual game, alternative, hidden-answer challenge and final mating board. |
| Recovery and reuse | A subsequent production command hit every stage cache. A separate finale scene preview rendered from the measured timeline. |
| Working interfaces | File/stdin CLI, separate output roots, stage reruns, per-beat edits, six logical roles and briefs, two provider protocols, versioned schemas, lock-protected spending and per-run logging. |

The final report has status **awaiting_review**. Automated decode, replay and interval checks ran to completion. A complete human listening review, subjective coaching assessment and publication approval are outstanding. [Quality report](production/pilot/opera-6b0acae615ba91fb/output/production_report.json) · [Measured media metadata](production/pilot/opera-6b0acae615ba91fb/output/media_probe.json)

## Provider use and accounting

Gemini 3.1 Flash-Lite returned explanations for all 33 moves. The originally proposed Gemini 2.5 Flash generation endpoint returned HTTP 404 after a TLS configuration issue on the first attempt. The working adapter verifies certificates using the local trust store. Gemini reported 1,287 input tokens and 1,034 output tokens on the successful call. Its estimated charge at published rates was **US$0.00187275**. Two unsuccessful attempts retain conservative reservations totaling US$0.02382020. The combined metered estimate and held reservations are **US$0.02569295** under the US$1 ceiling. Actual invoiced charges depend on credits and billing tier.

Google Cloud Neural2 is implemented and exercised with a mocked authenticated response. Application Default Credentials were unavailable in the pilot environment. Neural2 was not used in either delivered film. The configured Google voice can be exercised after local credential setup. The final replay incurred no additional model charges. The sample filenames, provider configuration and archived usage identify the source of the script and voice.

## Partial coverage

- General PGNs use engine candidates, deterministic board features and optional Gemini prose. The Opera-specific script, three challenges and richer overlays are authored for its verified score. Other games have simpler explanations and do not automatically receive these three challenges.
- Chess legality, terminal states, actual notation, candidate lines, board continuity and evidence links have deterministic checks. Free-form prose can still overstate a tactical conclusion. The review stage catches some forced-piece wording and leaves semantic assessment to the editor.
- The teaching score combines evaluation loss, forcing events, mate transitions and the result. Positional evidence includes geometric attacks, pins to the king, material, open files and legal captures. Strategic difficulty, style adaptation and advanced taxonomy remain limited.
- Caption intervals for separate sentences use measured clips. A long sentence that needs several two-line captions uses proportional timing within its measured boundaries. Key pilot arrows use sentence landmarks. Word-level forced alignment and a full perceptual sync audit remain future work.
- The visual output has a single 16:9 composition, a fixed orientation, one narrator and selective tactical arrows. The renderer accepts an explicit frame rate. Runtime targeting is an editorial preset. General duration fitting, multiple board themes and automated resolution selection remain open.
- Per-stage and per-scene caches support local recovery. Provider and repository versions, operating-system voice changes and alternate Stockfish builds can change regenerated media. Keep the approved inputs and generated audio for repeatable playback.
- The six roles have individual contracts and prompts. Phase 1 runs them in one process. Human review uses persisted files, edit overlays and scene previews.

## Future releases

The lane, speaker, position and cue identifiers provide the integration points for split-screen Parallel Universes, dual voices, Chess Detective rewinds, evaluation reveals, interactive challenges, historical retrieval, localization and vertical compositions. Later production work includes richer positional classifiers, a scene editor, timelines and graphs, companion websites, thumbnail and publishing assets, batch processing and optional service APIs. No uploads or external publishing took place.
