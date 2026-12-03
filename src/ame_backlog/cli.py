"""Native entry point and XDG paths."""

import argparse
import json
import os
import sqlite3
from dataclasses import asdict, fields
from pathlib import Path
from uuid import uuid4

from .purchases import Resolution, parse_list
from .store import INSTALLS, SORTS, SOURCES, STATUSES, TYPES, Filters, Game, Store


def xdg(variable: str, fallback: str) -> Path:
    base = Path(os.environ.get(variable, ""))
    return (base if base.is_absolute() else Path.home() / fallback) / "ame-backlog"


def load_filters(path: Path) -> Filters:
    try:
        values = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(values, dict):
            return Filters()
        options = {
            "source": ("Any", *SOURCES), "status": ("Any", *STATUSES),
            "membership": ("Any", "Yes", "No"), "install": ("Any", *INSTALLS),
            "kind": ("Any", *TYPES), "sort": SORTS,
        }
        defaults = Filters()
        return Filters(**{
            f.name: value for f in fields(Filters)
            if type(value := values.get(f.name)) is type(getattr(defaults, f.name))
            and (f.name not in options or value in options[f.name])
        })
    except (OSError, ValueError, RecursionError):
        return Filters()


def save_filters(path: Path, filters: Filters) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = path.with_name(f".{uuid4().hex}.json")
    with temporary.open("x", encoding="utf-8") as file:
        json.dump(asdict(filters), file)
    temporary.replace(path)


def demo_store() -> Store:
    store = Store(":memory:")
    games = [store.save(game) for game in (
        Game("Lanterns of the Paper Moon", backlog=1, install="Installed", rating=8,
             notes="Fictional demo entry.\nExplore the clockwork observatory."),
        Game("Cloud Orchard Express", source="Recomp", backlog=1, status="On Hold"),
        Game("Pocket Comet Cartography", source="Emulated", status="Completed"),
    )]
    example = f"{games[0].title} - PHP 25\nFictional Stardust Kit - PHP 8.50 [gift sent]"
    _, lines = parse_list(example)
    store.import_purchases(example, {
        1: Resolution(games[0].title, 2500, "", "Personal", "Game", game_id=games[0].id),
        2: Resolution.from_line(lines[1]),
    }, None)
    return store


def main() -> int:
    parser = argparse.ArgumentParser(description="Offline game library and backlog")
    parser.add_argument("--demo", action="store_true", help="use an in-memory fictional library")
    args = parser.parse_args()
    # Developer event traces can include pasted secrets; demo must not read external CSS.
    for name in ("TEXTUAL_LOG", "TEXTUAL", "TEXTUAL_DEBUG", "TEXTUAL_SCREENSHOT", "TEXTUAL_PRESS"):
        os.environ.pop(name, None)
    if args.demo:
        os.environ.pop("TEXTUAL_CSS", None)
    try:
        from .ui import BacklogApp
    except ModuleNotFoundError as error:
        if error.name != "textual":
            raise
        parser.exit(1, "Textual is required to launch the terminal UI.\n")
    try:
        if args.demo:
            store, preferences, backups = demo_store(), None, None
        else:
            data = xdg("XDG_DATA_HOME", ".local/share")
            preferences = xdg("XDG_CONFIG_HOME", ".config") / "filters.json"
            backups = data / "backups"
            store = Store(data / "library.sqlite3")
        try:
            BacklogApp(store, preferences, backups).run()
        finally:
            store.close()
    except (OSError, ValueError, sqlite3.Error):
        parser.exit(1, "Could not open or run the local library.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
