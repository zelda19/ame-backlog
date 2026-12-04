# ame-backlog

An offline-first terminal app for keeping a game library and choosing what to play next.

![The local game library in the ame-backlog terminal app](assets/ame%20back-log.png)

Track games and an opt-in backlog, import purchases, review spending, and make local backups. Steam sync and install detection are on-demand.

## Project status

The v1.0 milestone passed independent review and real-terminal checks. I also confirmed the global command works, and a live Steam sync returned 100 entries with confirmed games visible. This doesn't establish library or DLC completeness, and real-drive detection remains unverified. See the [plan](docs/06-plan.md), [product requirements](docs/01-prd.md), and [release notes](RELEASE-NOTES.md).

## Native installation and use

You'll need Python 3.10 or newer and an existing pipx setup. Clone this repository, enter its directory, and install from source; pipx may fetch build and runtime dependencies:

```sh
pipx install .
ame-backlog --help
ame-backlog --demo
ame-backlog
```

The last command opens your persistent library. Make sure the pipx executable directory is on your `PATH`. I tested a local wheel in isolation; this isn't a GitHub download. A working global command on my end doesn't confirm which installer or executable path you'll end up using.

`ame-backlog` opens Backlog. Press `l` to switch Library/Backlog, `n` to add a game, and `b` to queue or remove a selected entry. Use arrows or `j`/`k` to move, Enter for details, Tab for controls, Esc to go back, `/` to search, `f` for filters, and `?` for help. `p` picks from Backlog; `i` picks an installed entry. Ctrl+Q quits. `--demo` uses editable fictional entries in memory; no preferences or snapshots are read or written.

Press F6 to paste purchases or load a UTF-8 TXT file in normal mode. Enter one row per line, e.g. `Fictional Rocket - PHP 50.25` or `Fictional Moon - 10 [gift sent]`. Use your terminal's paste shortcut, then Tab to reach the preview button, arrows or `j`/`k` to select a row, and Enter to edit, link, create, leave unlinked, or skip. Resolve overlaps explicitly; Esc cancels an uncommitted preview, with confirmation for unsaved edits. Ctrl+T shows spending; gifts received add no spending, and gifts sent don't add ownership. Demo mode only accepts fictional paste and disables TXT import.

In normal mode, F7 opens Steam sync and F8 opens read-only install detection. Sync records positive observations, not proof of a complete library; detection leaves unavailable installs unknown and respects manual overrides. Both are disabled in demo mode.

The database lives at `$XDG_DATA_HOME/ame-backlog/library.sqlite3` (default `~/.local/share/ame-backlog/library.sqlite3`); snapshots go in `$XDG_DATA_HOME/ame-backlog/backups/` (default `~/.local/share/ame-backlog/backups/`). Preferences are stored at `$XDG_CONFIG_HOME/ame-backlog/filters.json` (default `~/.config/ame-backlog/filters.json`). Imports back up before writing. Use Ctrl+B for a snapshot and Ctrl+R to choose a snapshot path, validate it, and confirm restore; a recovery snapshot preserves the prior library. Snapshots contain library and purchase fields, including raw purchase rows, notes, and manual paths, but no preferences or credentials managed by the app. Keep personal TXT files and snapshots out of version control, and don't enter secrets in these fields.

Steam responses establish positive observations, not library completeness. Account-specific feasibility checks don't establish coverage for other accounts. Install detection is read-only, but a missing drive produces an unknown status, not proof of uninstallation.

## Architecture

The Python [Textual](https://textual.textualize.io/) interface calls local services for library, purchase, sync, detection, and backup operations. SQLite stores the library; preferences and JSON snapshots are kept separately. Steam sync uses HTTPS, and install detection reads local manifests with srctools. See the [technical design](docs/02-trd.md) and [schema](docs/05-schema.md).