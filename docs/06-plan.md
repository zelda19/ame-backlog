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
- **Steam completeness lesson:** An anchored, equal-count response can still omit a previously returned app; record positive observations separately and never infer absence from the response.
- **Picker lesson:** A restored legacy Steam omission means ownership is unknown, not that the game is missing; picker eligibility uses installation evidence and backlog rules instead.
- [x] Implement the approved sync path and read-only install detection, including safeguards and overrides.
- **Verify:** The user reported all 22 real-terminal checks passed. The coder reported a fresh isolated `.phase1-check-9ITC3WIC/venv/bin/python -sB -m unittest discover -s tests -p test_phase3.py -v` run passed 11 tests in 6.596s, exit 0. The prior isolated full regression, `.phase1-check-9ITC3WIC/venv/bin/python -sB -m unittest discover -s tests -v`, passed 25 tests in 48.695s. Independent milestone review: PASS. The user later reported live app sync returned 100 entries with confirmed games visible; this does not establish completeness. Real-drive detection remains unverified.

## Phase 4: Daily use and release
- [x] Build and evaluate an isolated fictional Textual prototype. The user explicitly approved the refined design for production implementation.
- **Resize lesson:** Use the resize event’s size for responsive rendering; the app’s cached size can still describe the previous frame when the public handler runs.
- **Purchase draft lesson:** Compare all raw form values with the opening resolution before dismissing so Esc protects even invalid or unfinished edits.
- [x] Complete v1 features, statistics, backup/restore, privacy checks, and local release preparation.
- **Verify:** The user reported all 17 Phase 4 real-terminal checks passed. Independent review passed after the dirty purchase-row Esc fix. The coder reported the installed wheel command `python -sB -m unittest discover -s tests -v` passed 28 tests in 88.964s. Installed Fish `--help` and `--demo` checks at 80x24 and 140x36 exited 0 with no activation or `PYTHONPATH` and an explicit sandbox PATH. The user later reported the global command works; the installer and actual executable path remain unknown. Live sync evidence and the real-drive detection limit are noted above. Individual PRD criteria without mapped evidence remain unchecked; see the [PRD](01-prd.md).
- **Artifact:** The coder reported isolated wheel build, installation and pip check exit 0, plus metadata, entry point, wheel/source parity and CRC checks. Final local wheel: `dist/ame_backlog-1.0.0-py3-none-any.whl`; SHA-256 `3f2a3884b1370077e015ff84952bb4f77b29cd52e24910f6ebf242e491546392`. The reported `git diff --check` exited 0 before these documentation edits.

Target: December 9; not a completion commitment. The v1.0 milestone passed with the verification limits above.
