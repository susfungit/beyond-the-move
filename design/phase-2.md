# Educational production architecture

The existing CLI and ordered Python stages remain the entry point. A production root holds one directory per input digest. Edition 2 shares the engine position cache and identical phrase audio where possible. Each independently rendered scene has a content hash. A change to timing or a visual can trigger remuxing while cached engine queries and identical speech remain reusable.

```mermaid
flowchart LR
  PGN --> Game[PGN and validated positions]
  Game --> Search[Stockfish search and played lines]
  Search --> Coach[Coach notes and educational plan]
  Coach --> Story[Theme and position-linked lesson cards]
  Story --> Script[Commentary and provider adapter]
  Script --> Director[Storyboard and speech anchors]
  Director --> Review[Replay and evidence checks]
  Review --> Voice[Measured narration and captions]
  Voice --> Timeline[Frame timeline]
  Timeline --> Film[Board, overlays, evaluation history and MP4]
  Film --> Audit[Full media decode and quality report]
```

## Evidence and timing contracts

The [0.2 schema](../src/beyond_the_move/schemas/production-0.2.schema.json) specifies configuration, educational plan, narrative and storyboard. Stable game, analysis, script, timeline and report formats retain [0.1](../src/beyond_the_move/schemas/production-0.1.schema.json). The position IDs in the plan index the game’s FEN records. Variation and quiz solution positions use independent line IDs. The director emits the original fork as the scene exit on return. Each challenge records a question, candidates, accepted moves, engine continuation, difficulty, explanation and think time.

The board witness carries a relationship type, its square list, a meaning (placement, geometry, legal move or transition) and the exact spoken cue. Review reconstructs the position to verify the witness. The compositor uses one teaching diagram at a time and draws the before-position inset only when the narration compares positions. The material tally stays separate from the engine score. A cue anchor resolves to a sample in synthesized speech before it resolves to a video frame.

The analysis assigns a bounded importance score to every ply from engine loss and score change, candidate gap, mate status, mobility constraints, observed material offers and board motifs. This is a teaching heuristic. A check alone is insufficient evidence of forced mate. Search supplies candidate lines and selected alternatives receive a deeper restricted search. Branch labels compare the candidate to the played move at the same root and base analysis depth. The variation comparison panel identifies its search depth explicitly.

The coach spaces questions and favors different challenge types. Prediction asks for the recorded move. A best-move question can accept competitive MultiPV candidates. A check-identification question accepts any legal evasion and records the checking squares. The short mating quiz requires exhaustive verification after the proposed first move, plus an engine line that reaches actual checkmate. Explanations and the solution animation follow the question and its measured countdown. A supporting line illustrates one defense.

The narrative ranks teaching positions and chooses three lessons with an example and an action. The director uses importance to place chapter breaks, shorten routine explanations, allocate holds and select diagram cues. Policy code runs locally. Only the commentary role optionally calls an LLM. A malformed provider script or rejected supported claim gets one local evidence-based correction. A failed director plan can be reconstructed and revalidated once. A second failure stops the stage and the failure receipt identifies the owner. The system preserves edited scripts for explicit human revision.

## Production configuration

Use [the example profile](../profiles/education.json) with `--config`. Its contents overlay the existing production defaults. The default edition is 2 for normal CLI runs and 1 for the archived replay. Specify `--edition 1` for the earlier general pipeline. Use separate roots when retaining multiple cuts of the same input.

| Field | Default | Effect |
|---|---:|---|
| challenge_count, variation_count | 3, 2 | Maximum number of spaced quizzes and independent analytical branches |
| education.critical | 0.58 | Critical threshold on the 0–1 importance scale |
| education.swing_cp | 90 | Significant loss or centipawn swing |
| education.gap_cp | 85 | Candidate separation used in defensive-resource scoring |
| education.answer_cp | 30 | Search tolerance for competitive best-move answers |
| education.min_spacing | 3 | Minimum plies between viewer questions |
| education.max_branch_plies | 6 | Upper bound for selected alternatives. A proven quiz mate can show its full three-ply solution. |
| education.countdown | 6 | Silent thinking time in seconds, from 0 through 30 |
| education.evaluation_mode | after_commentary | Default graph policy, overridden by CLI `--evaluation` |

| Evaluation mode | What the viewer sees |
|---|---|
| always | Actual-game history to the current position. The quiz question screens still conceal the graph. |
| hidden | Graph suppressed throughout, including the summary. |
| after_commentary | The move’s evaluation appears at the measured end of the explanation. |
| after_challenge | Actual-game history reappears during the answer sequence. |
| after_variation | The restored fork shows the played and alternative root scores beside the actual-game history. |

Visible summaries show the complete history. Hypothetical play never appends scores to that history. The graph uses a compressed White-relative centipawn axis and distinct mate markers. Dates, event and result come from the supplied score. The director presents the result only during the closing section.

## Verification

Run `.venv/bin/python -m pytest -q` for all tests. Use `tests/test_phase2.py` for position witnesses, score policies, hidden-answer and restore checks, and validation failures. `tests/test_end_to_end.py` exercises both editions using real Stockfish, synthetic fixture audio, real encoding, decoding and cache reuse. The delivered demonstration films use audible system narration. Their own measured checks and stream metadata live under `output`. The human listening and coaching review remains an editorial step.
