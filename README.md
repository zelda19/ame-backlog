# ame-backlog
games backlog manager

## Project status

The offline slice and Phase 2 purchase import and spending totals passed verification. See the [phased plan](docs/06-plan.md) and [product requirements](docs/01-prd.md). Steam sync and install detection are not implemented.

## Native installation and use

Python 3.10 or newer is required. When installation is explicitly approved, run `pipx install .` from this checkout (requires an existing pipx setup; may fetch build and runtime dependencies). In a fresh terminal with pipx's bin directory already on `PATH`, run `ame-backlog --help`, then `ame-backlog --demo`. The user reported that fresh-terminal manual acceptance passed.

`ame-backlog` opens Backlog. Press `l` for Library, `n` to add a game, and `b` on a selected Library entry to queue it. Use arrows or `j`/`k` to move, Enter for details, `/` to search, `f` for filters, and `?` for help. `--demo` uses editable fictional entries in memory; no preferences or snapshots are read or written.

From the Backlog or Library list, press F6 to paste purchases or load UTF-8 TXT in normal mode. Enter one row per line, e.g. `Fictional Rocket - PHP 50.25` or `Fictional Moon - 10 [gift sent]`. Use your terminal's paste shortcut, then Tab to reach the preview button, arrows or `j`/`k` to select a row, and Enter to edit, link, create, leave unlinked, or skip. Resolve overlaps explicitly; Esc cancels an uncommitted preview. Ctrl+T shows spending; gifts received add no spending and gifts sent do not add ownership. Demo accepts fictional paste only and disables TXT import.

The library and snapshots live under `$XDG_DATA_HOME/ame-backlog` (default `~/.local/share/ame-backlog`); preferences live under `$XDG_CONFIG_HOME/ame-backlog` (default `~/.config/ame-backlog`). Imports back up before writing. Use Ctrl+B for a snapshot and Ctrl+R to validate and restore one, keeping a recovery snapshot of the prior library. Snapshots contain library and purchase fields, including raw purchase rows, notes, and manual paths, but no preferences or credentials managed by the app. Keep personal TXT and snapshots out of version control and don't enter secrets in these fields.

## AI assistance

AI assisted planning, documentation, and the initial Phase 1 implementation.
