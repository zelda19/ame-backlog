# ame-backlog

An offline-first terminal app for keeping a game library and choosing what to play next.

![The local game library in the ame-backlog terminal app](assets/ame%20back-log.png)

Track games and an opt-in backlog, import purchases, review spending, and make local backups. Steam sync and install detection are on demand.

## Project status

The v1.0 milestone passed independent review and user-reported real-terminal checks. The user also reported that the global command works and that live app Steam sync returned 100 entries with confirmed games visible. This does not establish library or DLC completeness; real-drive detection remains unverified. See the [plan](docs/06-plan.md), [product requirements](docs/01-prd.md), and [release notes](RELEASE-NOTES.md).

## Native installation and use

Python 3.10 or newer and an existing pipx setup are required. Clone this repository, enter its directory, and install from source; pipx may fetch build and runtime dependencies:

```sh
pipx install .
ame-backlog --help
ame-backlog --demo
ame-backlog
```

The last command opens the persistent library. Ensure the pipx executable directory is on your `PATH`. A local wheel was tested in isolation; it is not a GitHub download. The user's working global command does not establish which installer or executable path was used.

`ame-backlog` opens Backlog. Press `l` to switch Library/Backlog, `n` to add a game, and `b` to queue or remove a selected entry. Use arrows or `j`/`k` to move, Enter for details, Tab for controls, Esc to go back, `/` to search, `f` for filters, and `?` for help. `p` picks from Backlog; `i` picks an installed entry. Ctrl+Q quits. `--demo` uses editable fictional entries in memory; no preferences or snapshots are read or written.

Press F6 to paste purchases or load UTF-8 TXT in normal mode. Enter one row per line, e.g. `Fictional Rocket - PHP 50.25` or `Fictional Moon - 10 [gift sent]`. Use your terminal's paste shortcut, then Tab to reach the preview button, arrows or `j`/`k` to select a row, and Enter to edit, link, create, leave unlinked, or skip. Resolve overlaps explicitly; Esc cancels an uncommitted preview, with confirmation for unsaved edits. Ctrl+T shows spending; gifts received add no spending and gifts sent do not add ownership. Demo accepts fictional paste only and disables TXT import.

In normal mode, F7 opens Steam sync and F8 opens read-only install detection. Sync records positive observations, not proof of a complete library; detection leaves unavailable installs unknown and respects manual overrides. Both are disabled in demo mode.

The database is `$XDG_DATA_HOME/ame-backlog/library.sqlite3` (default `~/.local/share/ame-backlog/library.sqlite3`); snapshots are in `$XDG_DATA_HOME/ame-backlog/backups/` (default `~/.local/share/ame-backlog/backups/`). Preferences are `$XDG_CONFIG_HOME/ame-backlog/filters.json` (default `~/.config/ame-backlog/filters.json`). Imports back up before writing. Use Ctrl+B for a snapshot and Ctrl+R to choose a snapshot path, validate it, and confirm restore; a recovery snapshot preserves the prior library. Snapshots contain library and purchase fields, including raw purchase rows, notes, and manual paths, but no preferences or credentials managed by the app. Keep personal TXT and snapshots out of version control and don't enter secrets in these fields.

Steam responses establish positive observations, not library completeness. Account-specific feasibility probes do not establish coverage for other accounts. Install detection is read-only, but a missing drive produces unknown status, not proof of uninstallation.

## Architecture

The Python [Textual](https://textual.textualize.io/) interface calls local services for library, purchase, sync, detection, and backup operations. SQLite stores the library; preferences and JSON snapshots are separate. Steam sync uses HTTPS, and install detection reads local manifests with srctools. See the [technical design](docs/02-trd.md) and [schema](docs/05-schema.md).

## AI assistance

AI assisted planning, documentation, and development.
