<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white">
  <img src="https://img.shields.io/badge/Textual-TUI-5A4FCF">
  <img src="https://img.shields.io/badge/SQLite-local%20storage-003B57?logo=sqlite&logoColor=white">
  <img src="https://img.shields.io/badge/status-v1.0-2ea44f">
</p>

# ame-backlog

An offline-first terminal app for keeping a game library and choosing what to play next.

![The local game library in the ame-backlog terminal app](assets/ame%20back-log.png)

Track games and an opt-in backlog, import purchases, review spending, and make local backups. Steam sync and install detection are on-demand.

---

## Project status

The v1.0 milestone passed independent review and real-terminal checks. I confirmed the global command works, and a live Steam sync returned 100 entries with confirmed games visible.

**Scope notes:**
- This doesn't establish library or DLC completeness
- Real-drive detection remains unverified

Docs: [plan](docs/06-plan.md) · [product requirements](docs/01-prd.md) · [release notes](RELEASE-NOTES.md)

---

## Installation

Requires Python 3.10+ and an existing [pipx](https://pipx.pypa.io/) setup.

```sh
git clone <repo-url>
cd ame-backlog
pipx install .
```

```sh
ame-backlog --help
ame-backlog --demo
ame-backlog
```

The last command opens your persistent library. Make sure the pipx executable directory is on your `PATH`.

> I tested a local wheel in isolation — this isn't a GitHub download. A working global command on my end doesn't confirm which installer or executable path you'll end up using.

---

## Usage

### Navigation

| Key | Action |
|---|---|
| `l` | Switch Library / Backlog |
| `n` | Add a game |
| `b` | Queue or remove selected entry |
| `↑↓` / `j k` | Move selection |
| `Enter` | View details |
| `Tab` | Reach controls |
| `Esc` | Go back |
| `/` | Search |
| `f` | Filters |
| `?` | Help |
| `p` | Pick from Backlog |
| `i` | Pick an installed entry |
| `Ctrl+Q` | Quit |

`--demo` uses editable fictional entries in memory — no preferences or snapshots are read or written.

### Importing purchases

Press **F6** to paste purchases or load a UTF-8 TXT file in normal mode.

One row per line:
```
Fictional Rocket - PHP 50.25
Fictional Moon - 10 [gift sent]
```

- Paste with your terminal's shortcut, then `Tab` to reach the preview button
- Select a row with arrows or `j`/`k`, then `Enter` to edit, link, create, leave unlinked, or skip
- Resolve overlaps explicitly
- `Esc` cancels an uncommitted preview (confirms first if you have unsaved edits)
- `Ctrl+T` shows spending — gifts received add no spending, gifts sent don't add ownership

Demo mode only accepts fictional paste and disables TXT import.

### Steam sync and install detection

In normal mode:
- **F7** — Steam sync
- **F8** — read-only install detection

Both are disabled in demo mode.

> Sync records positive observations, not proof of a complete library. Detection leaves unavailable installs unknown and respects manual overrides. Account-specific feasibility checks don't establish coverage for other accounts. A missing drive produces an unknown status, not proof of uninstallation.

---

## Data locations

| Data | Path |
|---|---|
| Library database | `$XDG_DATA_HOME/ame-backlog/library.sqlite3` (default `~/.local/share/ame-backlog/library.sqlite3`) |
| Backups/snapshots | `$XDG_DATA_HOME/ame-backlog/backups/` (default `~/.local/share/ame-backlog/backups/`) |
| Preferences | `$XDG_CONFIG_HOME/ame-backlog/filters.json` (default `~/.config/ame-backlog/filters.json`) |

- Imports back up automatically before writing
- `Ctrl+B` creates a manual snapshot
- `Ctrl+R` lets you choose, validate, and confirm restoring a snapshot (a recovery snapshot preserves the prior library)

**Snapshot contents:** library and purchase fields, including raw purchase rows, notes, and manual paths. No preferences or app-managed credentials.

> Keep personal TXT files and snapshots out of version control, and don't put secrets in these fields.

---

## Architecture

The Python [Textual](https://textual.textualize.io/) interface calls local services for library, purchase, sync, detection, and backup operations.

- **Storage:** SQLite for the library; preferences and JSON snapshots are kept separately
- **Steam sync:** HTTPS
- **Install detection:** reads local manifests with `srctools`

Further reading: [technical design](docs/02-trd.md) · [schema](docs/05-schema.md)