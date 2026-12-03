# Plan

One phase at a time. Tick a box only after its verification passes.

## Phase 0: Feasibility
- Steam feasibility decision reached: use `GetOwnedGames` over HTTPS with a personal owner key in the `x-webapi-key` header. Keep the key session-only; see the [TRD](02-trd.md).
- User-reported probes, not agent-run checks: with Profile and Game details public and total playtime private, authentication succeeded and 100 games, titles, and positive minutes were observed. With Game details private, authentication again succeeded and 100 games, titles, and positive minutes were observed; a known owned app matched.
- These observations apply only to the tested account. Counts do not establish completeness. The report documents applicable terms and the stated daily ceiling; endpoint-specific throttling, coverage for other accounts, full and empty response semantics, and DLC/free-license completeness remain uncertain. Discuss alternatives if access is unsupported; local detection is not a substitute.
- [x] Investigate remaining Steam questions against official Valve documentation; see the [verified evidence](research/2026-12-02-steam-and-vdf-evidence.md).
- [x] Evaluate VDF parsers: recommend srctools 2.7.0 for future install detection. It is heavier than `vdf` but has stronger maintenance evidence. No parser is installed in this phase; isolated integration checks are still pending.
- **Verify:** The 287-line evidence report passed scoped assertions and `git diff --check` in the prior handoff. The user did not provide the exact probe command or raw output.

## Phase 1: Local vertical slice
Local slice verified.
- **Test isolation lesson:** Give the preferences round-trip test its own file; sharing `filters.json` let its filters hide `Zeta` in the keyboard test during full discovery.
- [x] Implement local schema, library/backlog transitions, Textual navigation, and native installation.
- [x] Add isolated fictional demo and fixtures.
- **Verify:** The user reported fresh-terminal manual acceptance passed. The coder reported installed `ame-backlog --help` exited 0 outside the checkout without `PYTHONPATH`, and `python -m pip check` exited 0. After the preferences isolation correction, the coder reported venv Python ran `python -sB -m unittest discover -s tests -p test_phase1_ui.py -v` with 2 tests passed, and `python -sB -m unittest discover -s tests -v` with 6 tests passed in fake HOME/XDG. The independent reviewer inspected Phase 1 source, packaging, and tests: PASS with no blockers; `git diff --check` exited 0. The reviewer did not rerun tests. Future nonblocking coverage: hide/delete confirmations and the restore dialog.

## Phase 2: Purchases
- **Shortcut lesson:** Check framework defaults before assigning keys: Textual gives Ctrl+P priority for its command palette, so purchase import uses F6 instead.
- [x] Implement preview, provenance, linking and atomic import, plus spending calculations.
- **Verify:** `PYTHONPATH=src .phase1-check-9ITC3WIC/venv/bin/python -sB -m unittest discover -s tests -v` passed all 14 tests in 37.051s using isolated test paths. A terminal acceptance run with fictional data previewed and imported one purchase, displayed PHP 2.00 personal spending, and confirmed one persisted row. Independent review found no significant confirmed defects.

## Phase 3: Sync and detection
- **Keyboard focus lesson:** Set `AUTO_FOCUS` to the result dialog’s Close button; a focusable scroll container otherwise takes Enter without dismissing the dialog.
- [ ] Implement the approved feasible sync path and read-only install detection, including failure safeguards and overrides.
- **Verify:** Exercise complete, partial, failed and ambiguous responses, missing minutes, and missing drives using fixtures; exact commands and outcomes TBD.

## Phase 4: Daily use and release
- [ ] Before Phase 4 UI implementation, delegate a small interactive Textual prototype to Coder medium, using the available prototype skill then and isolated fictional data. The user evaluates it and explicitly approves the final design before production UI work. No prototype is approved or built by this plan entry.
- [ ] Complete remaining v1 features, statistics, backup/restore, privacy checks, and release preparation.
- **Verify:** Exercise all v1 acceptance criteria, including recovery and demo isolation; exact commands and outcomes TBD.
- **Proposed usability acceptance:** At 80x24 and larger, use the fictional demo without a mouse, README, or shortcut cheat sheet. Move a game from Library to Backlog, complete it and find it again in Library, then preview and correct a purchase and cancel without changing spending. Verify visible focus and navigation.

Target: December 9; not a completion commitment. Phase 0 research and Phase 1 and Phase 2 verification are complete; later phases remain open.
