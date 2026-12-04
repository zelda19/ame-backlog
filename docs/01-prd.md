# PRD

## Problem
Keep a complete game library and a deliberately selected backlog usable offline.

## Users
One user, on one local installation, with at most one manually synced Steam account.

## MVP features
- Maintain a library of Steam, recomp, emulated, and other manual entries. Backlog membership is opt-in; library entries are never automatically added.
- Track Not Started, Currently Playing, On Hold, Completed, or Dropped independently of installation. Completing or dropping removes backlog membership; removing membership does not change status. Requeueing preserves prior completion.
- Search titles and notes; filter source, status, backlog, installation, and type; sort by title, rating, price, playtime, or date. Remember settings.
- Create, edit, hide, and delete entries with confirmation; remember deleted Steam appids. Preserve spending when an entry is unlinked. Support optional 1–10 ratings and multiline notes.
- Pick a random unfinished opted-in game without mutations. Skip hidden, held, and missing entries by default; offer installed-only selection.
- Manually sync one account using the authentication decision in the [TRD](02-trd.md). Detect installs on demand and allow manual overrides and paths.
- Preview, edit, link, leave unlinked, or skip pasted or TXT purchase rows before atomic import. Track personal spending, repeated purchases, gifts, and basic statistics.
- Back up before bulk operations; validate restores and retain a recovery copy. Provide an isolated fictional demo.

## Acceptance criteria
- The v1.0 milestone passed independent review; the user reported all 17 Phase 4 real-terminal checks passed. See [verification evidence and limits](06-plan.md#phase-4-daily-use-and-release). Individual criteria below remain unchecked where the supplied evidence does not map a specific result to the criterion.
- [ ] The library, backlog, state transitions, search, filters, sorting, picker, and CRUD behave as specified above.
- [ ] Purchase aggregate acceptance: 30 rows, PHP 7,234.77 total, including PHP 293.96 gift sent and PHP 6,940.81 personal spending. Use fictional fixtures; do not commit personal rows or names.
- [ ] Sync and detection meet the safety rules in [App flow](04-appflow.md).
- [ ] Native installation makes `ame-backlog` available from any terminal. The fictional demo reads or writes no personal data and uses no network.
- [ ] Backups, restore validation, and recovery preserve data without including secrets.

## Exclusions (out of scope)
- Detailed replay history, advanced purchases, bundles and statistics, achievements, launching games, and background sync are outside v1. CSV is secondary; all other features above are mandatory for v1.
