"""Local library rules and persistence; no terminal or network dependency."""

import json
import math
import re
import sqlite3
from dataclasses import asdict, dataclass, fields, replace
from datetime import date, datetime, timezone
from pathlib import Path
from random import choice
from uuid import uuid4

from .purchases import (
    GIFTS, MAX_AMOUNT, MAX_LINE, MAX_ROWS, Purchase, Resolution, parse_list, spending,
)
from .steam import OwnedGame, SyncError, account_id, app_id, minutes

SOURCES = ("Steam", "Recomp", "Emulated", "Other")
TYPES = ("Game", "DLC", "Other")
STATUSES = ("Not Started", "Currently Playing", "On Hold", "Completed", "Dropped")
INSTALLS = ("Unknown", "Installed", "Missing")
SORTS = ("Title", "Rating", "Price", "Playtime", "Date added")
FINISHED = STATUSES[-2:]


@dataclass(frozen=True)
class Game:
    title: str
    source: str = "Other"
    kind: str = "Game"
    status: str = STATUSES[0]
    backlog: int = 0
    hidden: int = 0
    rating: int | None = None
    notes: str = ""
    appid: int | None = None
    hours: float | None = None
    install: str = "Unknown"
    path: str = ""
    created: str = ""
    completed: str | None = None
    steam_minutes: int | None = None
    presence: str = "Unknown"
    detected_path: str = ""
    id: int | None = None

    @property
    def effective_install(self) -> str:
        return self.install if self.install != "Unknown" else (
            "Installed" if self.detected_path else "Unknown")


COLUMNS = tuple(f.name for f in fields(Game))
STEAM_COLUMNS = ("steam_minutes", "presence", "detected_path")
INSERT = f"INSERT INTO games ({', '.join(COLUMNS)}) VALUES ({', '.join('?' for _ in COLUMNS)})"
SELECT = f"SELECT {', '.join(COLUMNS)} FROM games"
PURCHASE_COLUMNS = tuple(f.name for f in fields(Purchase))
PURCHASE_SELECT = f"SELECT {', '.join(PURCHASE_COLUMNS)} FROM purchases"
PURCHASE_INSERT = f"INSERT INTO purchases VALUES ({', '.join('?' for _ in PURCHASE_COLUMNS)})"
SNAPSHOT_LIMIT = 32 * 1024 * 1024


def valid_id(value: object) -> bool:
    return type(value) is int and 0 < value <= 2**63 - 1


def validate_purchase(row: Purchase) -> None:
    if (not isinstance(row.list_hash, str) or not re.fullmatch("[0-9a-f]{64}", row.list_hash)
            or type(row.occurrence) is not int or not 1 <= row.occurrence <= MAX_ROWS
            or any(not isinstance(text, str) or len(text) > MAX_LINE
                   or "\0" in text or len(text.splitlines()) > 1
                   for text in (row.raw, row.title, row.annotations))
            or not row.raw.strip() or not row.title.strip()
            or (row.cents is not None and (type(row.cents) is not int
                                          or not 0 <= row.cents <= MAX_AMOUNT))
            or row.gift not in GIFTS or row.kind not in ("Game", "DLC")
            or any(i is not None and not valid_id(i) for i in (row.game_id, row.parent_id))
            or (row.gift == "Gift sent" and row.game_id is not None)
            or (row.kind != "DLC" and row.parent_id is not None)):
        raise ValueError("Invalid purchase: check title, amount, type, gift and links.")


def validate_links(row: Purchase, kinds: dict[int, str]) -> None:
    if row.game_id is not None and kinds.get(row.game_id) != row.kind:
        raise ValueError("Choose an existing library entry of the same type.")
    if row.parent_id is not None and kinds.get(row.parent_id) != "Game":
        raise ValueError("Choose a base game for the DLC parent, or leave it blank.")


def validate(game: Game) -> None:
    if not isinstance(game.title, str) or not game.title.strip():
        raise ValueError("Title is required.")
    if (game.source not in SOURCES or game.kind not in TYPES
            or game.status not in STATUSES or game.install not in INSTALLS):
        raise ValueError("Invalid source, type, status, or installation state.")
    if any(type(v) is not int or v not in (0, 1) for v in (game.backlog, game.hidden)):
        raise ValueError("Invalid library flags.")
    if game.status in FINISHED and game.backlog:
        raise ValueError("Finished entries cannot be in the backlog.")
    if game.rating is not None and (type(game.rating) is not int or not 1 <= game.rating <= 10):
        raise ValueError("Rating must be a whole number from 1 to 10.")
    if game.appid is not None and (not valid_id(game.appid) or game.source != "Steam"):
        raise ValueError("Only a Steam entry can have a positive Steam app ID.")
    if game.hours is not None and (type(game.hours) not in (float, int)
                                  or not 0 <= game.hours <= 1e12
                                  or not math.isfinite(game.hours)):
        raise ValueError("Manual hours must be a finite nonnegative number.")
    if not isinstance(game.notes, str) or not isinstance(game.path, str):
        raise ValueError("Notes and install path must be text.")
    if (game.presence not in ("Unknown", "Returned", "Not returned")
            or (game.steam_minutes is not None and not minutes(game.steam_minutes))
            or not isinstance(game.detected_path, str)
            or (game.detected_path and (not Path(game.detected_path).is_absolute()
                                       or not game.detected_path.isprintable()))
            or (game.appid is None and (game.steam_minutes is not None
                                      or game.presence != "Unknown" or game.detected_path))):
        raise ValueError("Invalid Steam state.")
    if game.id is not None and not valid_id(game.id):
        raise ValueError("Invalid library ID.")
    for value in (game.created,) if game.completed is None else (game.created, game.completed):
        if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
            raise ValueError("Invalid library date.")
    if game.status == "Completed" and game.completed is None:
        raise ValueError("Completed entries need a completion date.")


@dataclass(frozen=True)
class Filters:
    query: str = ""
    source: str = "Any"
    status: str = "Any"
    membership: str = "Any"
    install: str = "Any"
    kind: str = "Any"
    sort: str = "Title"
    show_hidden: bool = False


def matches(game: Game, filters: Filters, backlog: bool) -> bool:
    return (
        (game.backlog or not backlog)
        and (not game.hidden or filters.show_hidden)
        and (filters.query.casefold() in game.title.casefold()
             or filters.query.casefold() in game.notes.casefold())
        and all(expected in ("Any", actual) for expected, actual in (
            (filters.source, game.source), (filters.status, game.status),
            (filters.membership, "Yes" if game.backlog else "No"),
            (filters.install, game.effective_install), (filters.kind, game.kind),
        ))
    )


class Store:
    def __init__(self, database: Path | str):
        if isinstance(database, Path):
            database.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.db = sqlite3.connect(database)
        self.memory = database == ":memory:"
        self.db.execute("PRAGMA foreign_keys = ON")
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0, 1, 2, 3):
            self.close()
            raise ValueError("Unsupported library version.")
        if not version:
            try:
                self.db.executescript("""
                    BEGIN;
                    CREATE TABLE games (
                        title TEXT NOT NULL, source TEXT NOT NULL, kind TEXT NOT NULL,
                        status TEXT NOT NULL, backlog INTEGER NOT NULL, hidden INTEGER NOT NULL,
                        rating INTEGER, notes TEXT NOT NULL, appid INTEGER UNIQUE,
                        hours REAL, install TEXT NOT NULL, path TEXT NOT NULL,
                        created TEXT NOT NULL, completed TEXT, id INTEGER PRIMARY KEY AUTOINCREMENT
                    );
                    CREATE TABLE deleted_appids (appid INTEGER PRIMARY KEY);
                    PRAGMA user_version = 1;
                    COMMIT;
                """)
            except sqlite3.Error:
                self.close()
                raise
        if version < 2:
            try:
                self.db.executescript("""
                    BEGIN;
                    CREATE TABLE purchases (
                        list_hash TEXT NOT NULL, occurrence INTEGER NOT NULL, raw TEXT NOT NULL,
                        title TEXT NOT NULL, cents INTEGER, annotations TEXT NOT NULL,
                        gift TEXT NOT NULL, kind TEXT NOT NULL,
                        game_id INTEGER REFERENCES games(id) ON DELETE SET NULL,
                        parent_id INTEGER REFERENCES games(id) ON DELETE SET NULL,
                        PRIMARY KEY (list_hash, occurrence)
                    );
                    PRAGMA user_version = 2;
                    COMMIT;
                """)
            except sqlite3.Error:
                self.close()
                raise
        try:
            if version < 3:
                self.db.executescript("""
                    BEGIN;
                    ALTER TABLE games ADD COLUMN steam_minutes INTEGER;
                    ALTER TABLE games ADD COLUMN presence TEXT NOT NULL DEFAULT 'Unknown';
                    ALTER TABLE games ADD COLUMN detected_path TEXT NOT NULL DEFAULT '';
                    CREATE TABLE steam_sync (
                        singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
                        account TEXT NOT NULL, synced_at TEXT NOT NULL, game_count INTEGER NOT NULL
                    );
                    PRAGMA user_version = 3;
                    COMMIT;
                """)
            self.db.execute("""
                CREATE TABLE IF NOT EXISTS steam_observation (
                    singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
                    account TEXT NOT NULL, observed_at TEXT NOT NULL, game_count INTEGER NOT NULL
                )
            """)
        except sqlite3.Error:
            self.close()
            raise

    def close(self) -> None:
        self.db.close()

    def get(self, game_id: int) -> Game:
        row = self.db.execute(SELECT + " WHERE id = ?", (game_id,)).fetchone()
        if row is None:
            raise ValueError("Entry no longer exists.")
        return Game(*row)

    def save(self, game: Game) -> Game:
        old = self.get(game.id) if game.id is not None else None
        today = date.today().isoformat()
        completion = old.completed if old else None
        if game.status == "Completed" and (old is None or old.status != "Completed"):
            completion = today
        game = replace(game, title=game.title.strip(), created=old.created if old else today,
                       completed=completion, backlog=0 if game.status in FINISHED else game.backlog)
        if old and old.appid != game.appid:
            game = replace(game, steam_minutes=None, presence="Unknown", detected_path="")
        validate(game)
        values = tuple(asdict(game).values())
        with self.db:
            if old is None:
                game = self.insert_game(game)
            else:
                if old.kind != game.kind and self.db.execute(
                    "SELECT 1 FROM purchases WHERE game_id = ? OR parent_id = ? LIMIT 1",
                    (game.id, game.id),
                ).fetchone():
                    raise ValueError("Cannot change the type of an entry linked to purchases.")
                assignments = ", ".join(f"{name} = ?" for name in COLUMNS[:-1])
                self.db.execute(f"UPDATE games SET {assignments} WHERE id = ?", values)
            if game.appid is not None:
                self.db.execute("DELETE FROM deleted_appids WHERE appid = ?", (game.appid,))
        return game

    def steam_sync(self):
        """Legacy sync metadata, preserved but never written by GetOwnedGames."""
        return self.db.execute("SELECT account, synced_at, game_count FROM steam_sync").fetchone()

    def steam_observation(self):
        """Account, UTC time and row count of the latest accepted positive observation."""
        return self.db.execute("SELECT account, observed_at, game_count FROM steam_observation").fetchone()

    def steam_account(self):
        state = self.steam_observation() or self.steam_sync()
        return state[0] if state else None

    def verify_account(self, identity):
        bound = self.steam_account()
        if not account_id(identity) or (bound and identity != bound):
            raise SyncError("SteamID64 is invalid or differs from this library’s bound account. No changes made.")

    def reconcile_steam(self, identity: str, games: tuple[OwnedGame, ...], directory: Path) -> int:
        if self.memory or directory is None or not games:
            raise SyncError("Sync requires a nonempty response and a local pre-sync backup.")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self.verify_account(identity)
            previous = self.steam_observation() or self.steam_sync()
            known = dict(self.db.execute("SELECT appid, presence FROM games WHERE appid IS NOT NULL"))
            returned = {g.appid for g in games}
            prior_returned = {appid for appid, state in known.items() if state == "Returned"}
            if previous and (len(games) < previous[2]
                             or (prior_returned and not prior_returned & returned)):
                raise SyncError("Steam returned fewer games or an unrelated set. Possible partial response; no changes made.")
            self.backup(directory)
            deleted = {row[0] for row in self.db.execute("SELECT appid FROM deleted_appids")}
            for game in games:
                if game.appid in deleted:
                    continue
                if game.appid in known:
                    self.db.execute("UPDATE games SET presence = 'Returned', "
                                    "steam_minutes = COALESCE(?, steam_minutes) WHERE appid = ?",
                                    (game.minutes, game.appid))
                else:
                    self.insert_game(Game(game.title, source="Steam", appid=game.appid,
                                          steam_minutes=game.minutes, presence="Returned",
                                          created=date.today().isoformat()))
            # Count, overlap and a known owned app do not certify completeness.
            self.db.execute("INSERT OR REPLACE INTO steam_observation VALUES (1, ?, ?, ?)",
                            (identity, datetime.now(timezone.utc).isoformat(), len(games)))
        return len(returned - deleted)

    def record_detection(self, paths: dict[int, str], directory: Path) -> int:
        if self.memory or directory is None:
            raise ValueError("Detection requires a local pre-scan backup.")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            rows = list(self.db.execute("SELECT appid, detected_path FROM games WHERE appid IS NOT NULL"))
            changes = [(paths.get(appid, ""), appid) for appid, old in rows if paths.get(appid, "") != old]
            if changes:
                self.backup(directory)
                self.db.executemany("UPDATE games SET detected_path = ? WHERE appid = ?", changes)
        return sum(appid in paths for appid, _ in rows)

    def insert_game(self, game: Game) -> Game:
        # Called inside the caller's transaction, including bulk purchase imports.
        return replace(game, id=self.db.execute(INSERT, tuple(asdict(game).values())).lastrowid)

    def purchases(self) -> list[Purchase]:
        return [Purchase(*row) for row in self.db.execute(PURCHASE_SELECT + " ORDER BY rowid")]

    def overlaps(self, list_hash: str):
        exact, similar = set(), set()
        for row in self.purchases():
            if row.list_hash == list_hash:
                exact.add(row.occurrence)
            else:
                similar.update(row.fingerprints())
        return exact, similar

    def import_purchases(self, text: str, resolutions: dict[int, Resolution],
                         directory: Path | None) -> int:
        list_hash, lines = parse_list(text)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            exact, similar = self.overlaps(list_hash)
            kinds = dict(self.db.execute("SELECT id, kind FROM games"))
            pending = []
            for n, line in enumerate(lines, 1):
                resolution = resolutions.get(n)
                if n in exact or (resolution and resolution.skip):
                    continue
                if resolution is None and (line.error or line.gift != GIFTS[0] or line.kind == "DLC"):
                    raise ValueError(f"Row {n}: edit and confirm, or skip.")
                resolution = resolution or Resolution.from_line(line)
                row = resolution.purchase(list_hash, n, line)
                if row.fingerprints() & similar and not resolution.keep_overlap:
                    raise ValueError(f"Row {n}: possible overlap; explicitly keep or skip it.")
                validate_purchase(row)
                validate_links(row, kinds)
                if resolution.create and (row.game_id is not None or row.gift == "Gift sent"):
                    raise ValueError(f"Row {n}: a gift sent cannot create an owned copy.")
                pending.append((row, resolution.create))
            if not pending:
                return 0
            if directory is not None:
                self.backup(directory)
            elif not self.memory:
                raise ValueError("Import requires a pre-import backup.")
            for row, create in pending:
                if create:
                    game = self.insert_game(Game(row.title.strip(), kind=row.kind,
                                                 created=date.today().isoformat()))
                    row = replace(row, game_id=game.id)
                self.db.execute(PURCHASE_INSERT, tuple(asdict(row).values()))
        return len(pending)

    def purchase_totals(self):
        return spending(self.purchases())

    def prices(self):
        result = {}
        for game_id, cents in self.db.execute(
            "SELECT game_id, cents FROM purchases WHERE game_id IS NOT NULL"
            " AND gift = 'Personal' AND cents IS NOT NULL"
        ):
            result[game_id] = result.get(game_id, 0) + cents
        return result

    def set_backlog(self, game: Game, enabled: bool) -> Game:
        status = STATUSES[0] if enabled and game.status in FINISHED else game.status
        return self.save(replace(game, backlog=int(enabled), status=status))

    def delete(self, game_id: int) -> None:
        with self.db:
            removed = self.get(game_id)
            if removed.appid is not None:
                self.db.execute("INSERT OR IGNORE INTO deleted_appids VALUES (?)", (removed.appid,))
            self.db.execute("DELETE FROM games WHERE id = ?", (game_id,))

    def list(self, filters: Filters = Filters(), *, backlog: bool = False) -> list[Game]:
        games = [g for row in self.db.execute(SELECT)
                 if matches(g := Game(*row), filters, backlog)]
        games.sort(key=lambda g: (g.title.casefold(), g.id))
        if filters.sort == "Rating":
            games.sort(key=lambda g: g.rating or 0, reverse=True)
        elif filters.sort == "Price":
            prices = self.prices()
            games.sort(key=lambda g: prices.get(g.id, -1), reverse=True)
        elif filters.sort == "Playtime":
            games.sort(key=lambda g: (g.steam_minutes / 60 if g.steam_minutes is not None
                                     else g.hours if g.hours is not None else -1), reverse=True)
        elif filters.sort == "Date added":
            games.sort(key=lambda g: g.created, reverse=True)
        return games

    def pick(self, *, installed_only: bool = False) -> Game | None:
        candidates = [g for g in self.list(backlog=True) if g.status not in (*FINISHED, "On Hold")
                      and g.effective_install != "Missing"
                      and (not installed_only or g.effective_install == "Installed")]
        return choice(candidates) if candidates else None

    def backup(self, directory: Path, *, recovery: bool = False) -> Path:
        if not self.db.in_transaction:
            with self.db:
                self.db.execute("BEGIN")
                return self.backup(directory, recovery=recovery)
        payload = json.dumps({
            "version": 3,
            "games": [asdict(Game(*row)) for row in self.db.execute(SELECT)],
            "deleted_appids": [row[0] for row in self.db.execute("SELECT appid FROM deleted_appids")],
            "purchases": [asdict(row) for row in self.purchases()],
            "steam_sync": self.steam_sync(),
            "steam_observation": self.steam_observation(),
        }, ensure_ascii=True, allow_nan=False).encode("ascii")
        if len(payload) > SNAPSHOT_LIMIT:
            raise ValueError("Snapshot is too large.")
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        prefix = "recovery" if recovery else "backup"
        path = directory / f"{prefix}-{date.today()}-{uuid4().hex[:8]}.json"
        with path.open("xb") as file:
            file.write(payload)
        return path

    def restore(self, source: Path, directory: Path) -> Path:
        games, deleted, purchases, sync, observation = read_snapshot(source, include_sync=True)
        with self.db:
            # Block concurrent writers between the recovery snapshot and replacement.
            self.db.execute("BEGIN IMMEDIATE")
            recovery = self.backup(directory, recovery=True)
            self.db.execute("DELETE FROM purchases")
            self.db.execute("DELETE FROM games")
            self.db.execute("DELETE FROM deleted_appids")
            self.db.execute("DELETE FROM steam_sync")
            self.db.execute("DELETE FROM steam_observation")
            self.db.executemany(INSERT, (tuple(asdict(g).values()) for g in games))
            self.db.executemany("INSERT INTO deleted_appids VALUES (?)", ((i,) for i in deleted))
            self.db.executemany(PURCHASE_INSERT, (tuple(asdict(row).values()) for row in purchases))
            if sync is not None:
                self.db.execute("INSERT INTO steam_sync VALUES (1, ?, ?, ?)", sync)
            if observation is not None:
                self.db.execute("INSERT INTO steam_observation VALUES (1, ?, ?, ?)", observation)
        return recovery


def read_snapshot(source: Path, *, include_sync=False):
    # shortcut: small local libraries only; use a streaming format before raising this cap.
    with source.open("rb") as file:
        raw = file.read(SNAPSHOT_LIMIT + 1)
    if len(raw) > SNAPSHOT_LIMIT:
        raise ValueError("Snapshot is too large.")
    try:
        snapshot = json.loads(raw)
        if not isinstance(snapshot, dict):
            raise ValueError
        version = snapshot.get("version")
        keys = {"version", "games", "deleted_appids"}
        if version in (2, 3):
            keys.add("purchases")
        if version == 3:
            keys.add("steam_sync")
            if "steam_observation" in snapshot:
                keys.add("steam_observation")
        if (type(version) is not int or version not in (1, 2, 3) or set(snapshot) != keys
                or not isinstance(snapshot["games"], list) or not isinstance(snapshot["deleted_appids"], list)):
            raise ValueError
        games = []
        ids, appids = set(), set()
        columns = set(COLUMNS) if version == 3 else set(COLUMNS) - set(STEAM_COLUMNS)
        for row in snapshot["games"]:
            if not isinstance(row, dict) or set(row) != columns:
                raise ValueError
            game = Game(**row)
            validate(game)
            if game.id is None or game.id in ids or game.appid in appids:
                raise ValueError
            ids.add(game.id)
            if game.appid is not None:
                appids.add(game.appid)
            games.append(game)
        deleted = snapshot["deleted_appids"]
        if (not all(valid_id(i) for i in deleted) or len(set(deleted)) != len(deleted)
                or appids.intersection(deleted)):
            raise ValueError
        purchases, occurrences = [], set()
        kinds = {game.id: game.kind for game in games}
        rows = snapshot.get("purchases", [])
        if not isinstance(rows, list):
            raise ValueError
        for fields_ in rows:
            if not isinstance(fields_, dict) or set(fields_) != set(PURCHASE_COLUMNS):
                raise ValueError
            row = Purchase(**fields_)
            validate_purchase(row)
            validate_links(row, kinds)
            key = (row.list_hash, row.occurrence)
            if key in occurrences:
                raise ValueError
            occurrences.add(key)
            purchases.append(row)
        sync = snapshot.get("steam_sync")
        observation = snapshot.get("steam_observation")
        for state in (sync, observation):
            if state is None:
                continue
            if (not isinstance(state, list) or len(state) != 3 or not account_id(state[0])
                    or not isinstance(state[1], str) or type(state[2]) is not int
                    or not 1 <= state[2] <= 50_000):
                raise ValueError
            if datetime.fromisoformat(state[1]).tzinfo != timezone.utc:
                raise ValueError
        if sync and observation and sync[0] != observation[0]:
            raise ValueError
        if not (sync or observation) and any(g.presence != "Unknown" or g.steam_minutes is not None for g in games):
            raise ValueError
    except (ValueError, TypeError, RecursionError):
        raise ValueError("Invalid library snapshot (expected version 1, 2 or 3).") from None
    result = games, deleted, purchases
    return (*result, sync, observation) if include_sync else result
