# Beyond the Move contributor guide

Run commands from this directory. Use the existing staged Python CLI, the local source under `src/beyond_the_move` and the schema definitions packaged with it.

- Chess Coach owns verified board evidence, educational notes and challenge selection. Storytelling selects a theme, turning points and lesson cards. Commentary turns those inputs into a script through the selected text adapter.
- Video Director owns ordered scenes and cue placement. Quality Review replays game, branch and challenge paths. Production Orchestrator owns stage receipts, retries, cache invalidation and budget reservations. Each brief lives in `agents/prompts` under the package.
- Use UCI for move identity, SAN for display, explicit positions for diagrams and White-relative typed scores. A geometric attack can exist when moving the attacker is illegal. Validate hypothetical lines from their recorded roots and restore the exact actual position.
- Bind visuals and subtitles to measured speech anchors. Keep generated lessons tied to board evidence. Preserve the archived Phase 1 replay path and its edit digest when changing educational behavior.
- Use the reference text adapter and mock speech for tests. Run `.venv/bin/python -m pytest -q`. For a real local film, use `.venv/bin/btm produce --pgn fixtures/reti-tartakower.pgn --max-usd 0`.
- Update schema, prompt, validation and regression coverage together when changing a role boundary. Document measured production results separately from automated test fixtures.

## Signature investigations

Alex, Sam, Chess Detective and Variation Explorer own their independent briefs under `src/beyond_the_move/agents/prompts/`. Route their position requests through `agent_tools.Tools`. Record an evidence ID, actual search depth and explicit point of view whenever reporting a search. Preserve a separate state for each comparison lane and restore the mainline cursor after every optional scene.

Use `profiles/signature.json` with `--max-usd 0` for the local demonstration. Persist investigator failures and open questions, and validate both evidence and compiled shots before rendering. Keep per-speaker sentence caches and use measured sample offsets for dialogue. Run all three edition integration tests when changing shared media code. The [Phase 3 guide](design/phase-3.md) describes the role protocols, limits and artifacts.
