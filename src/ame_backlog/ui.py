"""Keyboard-first local library UI."""

import asyncio
import re
import sqlite3
from dataclasses import replace
from pathlib import Path

from rich.text import Text
from textual import events
from textual.app import App, ComposeResult
from textual.containers import Horizontal, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, Label, ListItem, ListView, Select, Static, TextArea

from .cli import load_filters, save_filters
from .detection import additional_roots, scan_installs
from .purchases import GIFTS, LIMIT, Resolution, amount, normalized, parse_list, php, spending
from .store import (
    INSTALLS, SORTS, SOURCES, STATUSES, TYPES, Filters, Game, Store, validate_links,
    validate_purchase,
)
from .steam import SyncError, fetch_owned, https_get

LOCAL_ERRORS = (OSError, ValueError, sqlite3.Error)
BANNER = r"""                        _                _         _
   __ _ _ __ ___   ___  | |__   __ _  ___| | __    | | ___   __ _   _ __ ___   __ _ _ __   __ _  __ _  ___ _ __
  / _` | '_ ` _ \ / _ \ | '_ \ / _` |/ __| |/ /____| |/ _ \ / _` | | '_ ` _ \ / _` | '_ \ / _` |/ _` |/ _ \ '__|
 | (_| | | | | | |  __/ | |_) | (_| | (__|   <_____| | (_) | (_| | | | | | | | (_| | | | | (_| | (_| |  __/ |
  \__,_|_| |_| |_|\___| |_.__/ \__,_|\___|_|\_\    |_|\___/ \__, | |_| |_| |_|\__,_|_| |_|\__,_|\__, |\___|_|
                                                            |___/                               |___/"""
BANNER_WIDTH = max(map(len, BANNER.splitlines()))


def select(name, options, value):
    return Select([(option, option) for option in options],
                  value=value, allow_blank=False, id=name)


class Dialog(ModalScreen):
    BINDINGS = [("escape", "dismiss_dialog", "Back")]

    def action_dismiss_dialog(self):
        self.dismiss(None)

    def on_input_submitted(self, event: Input.Submitted):
        event.stop()


class Confirm(Dialog):
    AUTO_FOCUS = "#cancel"

    def __init__(self, prompt):
        super().__init__()
        self.prompt = prompt

    def compose(self):
        yield Static(self.prompt, markup=False)
        with Horizontal(classes="actions"):
            yield Button("Cancel", id="cancel")
            yield Button("Confirm", id="confirm", variant="warning")

    def on_button_pressed(self, event: Button.Pressed):
        self.dismiss(event.button.id == "confirm")


class Editor(Dialog):
    AUTO_FOCUS = "#title"

    def __init__(self, store, game):
        super().__init__()
        self.store, self.game = store, game

    def compose(self):
        g = self.game
        yield Static("Edit game" if g.id else "Add game", classes="heading")
        with VerticalScroll():
            for name, label, value in (
                ("title", "Title", g.title), ("source", "Source", g.source),
                ("kind", "Type", g.kind), ("status", "Status", g.status),
                ("rating", "Rating (1–10, optional)", g.rating),
                ("appid", "Link by Steam app ID (optional; Source must be Steam)", g.appid),
                ("hours", "Manual playtime (hours, optional)", g.hours),
                ("install", "Manual install override (Unknown = use detection)", g.install),
                ("path", "Manual install path (not scanned)", g.path),
            ):
                yield Label(label)
                options = {"source": SOURCES, "kind": TYPES, "status": STATUSES, "install": INSTALLS}
                yield (select(name, options[name], value) if name in options
                       else Input("" if value is None else str(value), id=name))
            yield Label("Notes (Tab to leave)")
            yield TextArea(g.notes, id="notes", tab_behavior="focus")
        yield Static("", id="error", markup=False)
        with Horizontal(classes="actions"):
            yield Button("Save" if g.id else "Add to Library", id="save", variant="primary")
            yield Button("Cancel", id="cancel")

    def action_dismiss_dialog(self):
        g = self.game
        edited = any(self.query_one(f"#{name}", Input).value != ("" if value is None else str(value))
                     for name, value in (("title", g.title), ("rating", g.rating), ("appid", g.appid),
                                         ("hours", g.hours), ("path", g.path)))
        edited |= any(widget.value != getattr(g, widget.id) for widget in self.query(Select))
        edited |= self.query_one(TextArea).text != g.notes
        if edited:
            self.app.push_screen(Confirm("Discard changes to this game?"),
                                 lambda ok: self.dismiss(None) if ok else None)
        else:
            self.dismiss(None)

    def on_button_pressed(self, event: Button.Pressed):
        if event.button.id == "cancel":
            self.action_dismiss_dialog()
            return
        def text(name):
            return self.query_one(f"#{name}", Input).value.strip()

        def optional(name, convert):
            return convert(value) if (value := text(name)) else None

        def selected(name):
            return self.query_one(f"#{name}", Select).value

        try:
            saved = self.store.save(replace(
                self.game, title=text("title"), source=selected("source"), kind=selected("kind"),
                status=selected("status"), install=selected("install"), path=text("path"),
                notes=self.query_one(TextArea).text, rating=optional("rating", int),
                appid=optional("appid", int), hours=optional("hours", float),
            ))
        except LOCAL_ERRORS:
            self.query_one("#error", Static).update(
                "Could not save. Check title, rating, hours and unique Steam app ID."
            )
        else:
            self.dismiss(saved.id)


class FilterDialog(Dialog):
    AUTO_FOCUS = "#source"

    def __init__(self, filters):
        super().__init__()
        self.filters = filters

    def compose(self):
        yield Static("Filter library", classes="heading")
        with VerticalScroll():
            for name, label, options in (
                ("source", "Source", SOURCES), ("status", "Status", STATUSES),
                ("membership", "Backlog membership", ("Yes", "No")),
                ("install", "Install state", INSTALLS), ("kind", "Type", TYPES),
                ("sort", "Sort by", SORTS),
            ):
                yield Label(label)
                yield select(name, options if name == "sort" else ("Any", *options),
                             getattr(self.filters, name))
            yield Checkbox("Show hidden entries", self.filters.show_hidden)
        yield Button("Apply filters", variant="primary")

    def on_button_pressed(self, _event: Button.Pressed):
        self.dismiss(replace(
            self.filters,
            **{widget.id: widget.value for widget in self.query(Select)},
            show_hidden=self.query_one(Checkbox).value,
        ))


class RestoreDialog(Dialog):
    AUTO_FOCUS = "#snapshot"

    def compose(self):
        yield Static("Restore snapshot", classes="heading")
        yield Static("Restore replaces the library after validation and keeps a recovery snapshot.")
        yield Label("Snapshot file path")
        yield Input(placeholder="Snapshot file path", id="snapshot")
        yield Static("", id="error", markup=False)
        with Horizontal(classes="actions"):
            yield Button("Review restore", id="continue")
            yield Button("Cancel", id="cancel")

    def on_button_pressed(self, event: Button.Pressed):
        if event.button.id == "cancel":
            self.dismiss(None)
        elif path := self.query_one(Input).value.strip():
            self.dismiss(path)
        else:
            self.query_one("#error", Static).update("Enter a snapshot file path, or cancel.")
            self.query_one(Input).focus()


class SecretInput(Input):
    def post_message(self, message):
        if isinstance(message, (Input.Changed, Input.Blurred, Input.Submitted)):
            return False
        return super().post_message(message)

    def action_copy(self):
        pass

    def action_cut(self):
        self.delete_selection()


class SteamDialog(Dialog):
    AUTO_FOCUS = "#steam-id"

    def __init__(self, identity, request):
        super().__init__()
        self.identity = identity
        self.request = request

    def compose(self):
        with VerticalScroll():
            yield Static("Sync Steam library", classes="heading")
            yield Static("Sync only your own Steam account. Your key is sent only to Valve over HTTPS "
                         "and cleared after this request. A known owned game helps catch mismatches. "
                         "Link existing manual games by app ID before syncing; titles never auto-link.")
            yield Label("Your SteamID64" + (" (bound to this library)" if self.identity else ""))
            yield Input(self.identity or "", id="steam-id", max_length=17)
            yield Label("App ID of a game you know you own")
            yield Input(id="known-app", max_length=10)
            yield Label("Your personal Steam Web API key (masked)")
            yield SecretInput(id="steam-key", password=True, max_length=32)
            yield Checkbox("This is my account and my own key", id="own-account")
            yield Static("", id="error", markup=False)
            yield Button("Request sync", variant="primary")

    def action_dismiss_dialog(self):
        self.query_one(SecretInput).value = ""
        super().action_dismiss_dialog()

    async def on_button_pressed(self, event: Button.Pressed):
        if not self.query_one(Checkbox).value:
            self.query_one("#error", Static).update("Confirm this is your own account and key.")
            return
        anchor = self.query_one("#known-app", Input).value
        if re.fullmatch(r"[0-9]{1,10}", anchor) is None:
            self.query_one("#error", Static).update("Enter a known owned app ID.")
            return
        secret = self.query_one(SecretInput)
        key = secret.value
        secret.value = ""
        event.button.disabled = True
        self.query_one("#error", Static).update("Requesting Steam library…")
        text = await self.request(self.query_one("#steam-id", Input).value, int(anchor), key)
        self.dismiss(text)


class ScanDialog(Dialog):
    AUTO_FOCUS = "#roots"

    def compose(self):
        with VerticalScroll():
            yield Static("Detect Steam installations", classes="heading")
            yield Static("Scan native and Flatpak Steam libraries for known app IDs. Enter any additional "
                         "absolute library roots (parent of steamapps), one per line. "
                         "Paths are not saved as scan settings. Unknown is not uninstalled.")
            yield TextArea(id="roots", tab_behavior="focus")
            yield Static("", id="error", markup=False)
            yield Button("Scan read-only", variant="primary")

    def on_button_pressed(self, _event: Button.Pressed):
        try:
            roots = additional_roots(self.query_one(TextArea).text)
        except ValueError as error:
            self.query_one("#error", Static).update(str(error))
        else:
            self.dismiss(roots)


class SteamResult(Dialog):
    AUTO_FOCUS = "#close-result"

    def __init__(self, message):
        super().__init__()
        self.message = message

    def compose(self):
        with VerticalScroll():
            yield Static(self.message, markup=False)
            yield Button("Close", id="close-result", variant="primary")

    def on_button_pressed(self, _event: Button.Pressed):
        self.dismiss(None)


class Entries(ListView):
    BINDINGS = [("j", "cursor_down", "Down"), ("k", "cursor_up", "Up"),
                ("home", "first", "First"), ("end", "last", "Last")]

    def action_first(self):
        if self.children:
            self.index = 0

    def action_last(self):
        if self.children:
            self.index = len(self.children) - 1


class PurchaseInput(Dialog):
    AUTO_FOCUS = "#purchase-text"

    def __init__(self, allow_files):
        super().__init__()
        self.allow_files = allow_files

    def compose(self):
        with VerticalScroll():
            yield Static("Import purchases", classes="heading")
            yield Label("Paste text: one purchase per line, e.g. Fictional Moon - PHP 10.50 [gift sent].")
            yield TextArea(id="purchase-text", tab_behavior="focus")
            yield Button("Preview paste", id="preview-paste", variant="primary")
            if self.allow_files:
                yield Label("Open TXT file (UTF-8)")
                yield Input(placeholder="TXT file path", id="purchase-path")
                yield Button("Preview TXT", id="preview-file")
            else:
                yield Static("Demo: pasting is in memory only. TXT loading is disabled; use fictional rows.")
            yield Static("", id="error", markup=False)
            yield Button("Cancel import", id="cancel")

    def on_button_pressed(self, event: Button.Pressed):
        if event.button.id == "cancel":
            self.action_dismiss_dialog()
            return
        try:
            if event.button.id == "preview-paste":
                text = self.query_one(TextArea).text
            elif self.allow_files:
                path = Path(self.query_one("#purchase-path", Input).value.strip()).expanduser()
                with path.open("rb") as file:
                    raw = file.read(LIMIT + 1)
                if len(raw) > LIMIT:
                    raise ValueError("TXT file exceeds 256 KiB.")
                try:
                    text = raw.decode("utf-8")
                except UnicodeDecodeError:
                    raise ValueError("TXT file must be UTF-8.") from None
            else:
                return
            parsed = parse_list(text)
        except (OSError, ValueError) as error:
            self.query_one("#error", Static).update(
                "Could not read the TXT file." if isinstance(error, OSError) else str(error)
            )
        else:
            self.dismiss((text, *parsed))

    def action_dismiss_dialog(self):
        if self.query_one(TextArea).text.strip():
            self.app.push_screen(Confirm("Discard pasted text? Nothing has been imported."),
                                 lambda ok: self.dismiss(None) if ok else None)
        else:
            self.dismiss(None)


class PurchaseEditor(Dialog):
    AUTO_FOCUS = "#title"

    def __init__(self, resolution, line, games, similar, list_hash, n):
        super().__init__()
        self.resolution, self.line, self.games = resolution, line, games
        self.similar, self.list_hash, self.n = similar, list_hash, n
        self.kinds = {game.id: game.kind for game in games}

    def compose(self):
        r = self.resolution
        with VerticalScroll():
            yield Static(f"Row {self.n}: {self.line.raw}\n{self.line.error}", markup=False)
            yield Label("Title")
            yield Input(r.title, id="title")
            yield Label("PHP amount (blank = unknown, 0 = known zero)")
            yield Input("" if r.cents is None else php(r.cents), id="amount")
            yield Label("Annotations")
            yield Input(r.annotations, id="annotations")
            yield Label("Gift direction")
            yield select("gift", GIFTS, r.gift)
            yield Label("Purchase type")
            yield select("kind", ("Game", "DLC"), r.kind)
            yield Label("Resolve ownership (gift sent must stay unlinked)")
            yield Select([("Leave unlinked", 0), ("Create new library entry", -1),
                          *((Text(f"{g.title} [{g.source}/{g.kind} #{g.id}]"), g.id)
                            for g in self.games)],
                         value=-1 if r.create else r.game_id or 0, allow_blank=False, id="link")
            yield Static("", id="matches", markup=False)
            yield Label("DLC parent (optional; does not create an owned copy)")
            yield Select([("No parent link", 0), *((Text(f"{g.title} #{g.id}"), g.id)
                                                  for g in self.games if g.kind == "Game")],
                         value=r.parent_id or 0, allow_blank=False, id="parent")
            yield Checkbox("Keep this occurrence even if it overlaps another list",
                           r.keep_overlap, id="keep")
            yield Static("", id="error", markup=False)
            yield Button("Apply row", id="apply", variant="primary")
            yield Button("Skip row", id="skip")

    def action_dismiss_dialog(self):
        r = self.resolution
        original = {
            "title": r.title, "amount": "" if r.cents is None else php(r.cents),
            "annotations": r.annotations, "gift": r.gift, "kind": r.kind,
            "link": -1 if r.create else r.game_id or 0, "parent": r.parent_id or 0,
            "keep": r.keep_overlap,
        }
        if any(self.query_one(f"#{name}").value != value for name, value in original.items()):
            self.app.push_screen(Confirm("Discard changes to this purchase row?"),
                                 lambda ok: self.dismiss(None) if ok else None)
        else:
            self.dismiss(None)

    def on_mount(self):
        self.update_matches(self.resolution.title)

    def on_input_changed(self, event: Input.Changed):
        if event.input.id == "title":
            self.update_matches(event.value)

    def update_matches(self, title):
        ids = [str(g.id) for g in self.games if normalized(g.title) == normalized(title)]
        hint = "No exact title matches."
        if ids:
            hint = f"{'Ambiguous matches' if len(ids) > 1 else 'Match'}: #{', #'.join(ids)}. Select explicitly."
        self.query_one("#matches", Static).update(hint)

    def on_button_pressed(self, event: Button.Pressed):
        if event.button.id == "skip":
            self.dismiss(replace(self.resolution, skip=True))
            return

        def text(name):
            return self.query_one(f"#{name}", Input).value.strip()

        def selected(name):
            return self.query_one(f"#{name}", Select).value

        try:
            link = selected("link")
            r = Resolution(text("title"), amount(text("amount")), text("annotations"),
                           selected("gift"), selected("kind"), link if link > 0 else None,
                           selected("parent") or None, link == -1, self.query_one(Checkbox).value)
            row = r.purchase(self.list_hash, self.n, self.line)
            validate_purchase(row)
            validate_links(row, self.kinds)
            if r.create and r.gift == "Gift sent":
                raise ValueError("Gift sent cannot create an owned copy; choose Leave unlinked.")
            if row.fingerprints() & self.similar and not r.keep_overlap:
                raise ValueError("Possible overlap. Check Keep this occurrence, or skip the row.")
        except ValueError as error:
            self.query_one("#error", Static).update(str(error))
        else:
            self.dismiss(r)


def spending_text(totals):
    total, personal, sent, unknown = totals
    return (f"Known spend: {php(total)} · Personal: {php(personal)} · Gift sent: {php(sent)}"
            f" · Unknown spend: {unknown} row(s)")


class PurchasePreview(Dialog):
    def __init__(self, store, backups, text, list_hash, lines):
        super().__init__()
        self.store, self.backups = store, backups
        self.text, self.list_hash, self.lines = text, list_hash, lines
        self.exact, self.similar = store.overlaps(list_hash)
        self.games = store.list(Filters(show_hidden=True))
        self.resolutions = {}

    def compose(self):
        yield Static("Purchase preview", classes="heading")
        yield Static("↑/↓ or j/k: move · Enter: edit row · Tab: controls · Esc: cancel")
        yield Static("Ordinary rows default to unlinked. Resolve invalid, overlapping, gift and DLC rows.")
        yield Entries(id="purchase-rows")
        yield Static("", id="purchase-totals", markup=False)
        yield Static("", id="error", markup=False)
        with Horizontal(classes="actions"):
            yield Button("Import reviewed rows", id="import", variant="primary")
            yield Button("Next issue", id="next-issue")
            yield Button("Cancel import", id="cancel")

    async def on_mount(self):
        await self.refresh_rows(0)
        self.query_one(Entries).focus()

    async def refresh_rows(self, index):
        entries = self.query_one(Entries)
        await entries.clear()
        labels, ready = [], []
        self.issues = []
        for n, line in enumerate(self.lines, 1):
            r = self.resolutions.get(n)
            proposed = r or Resolution.from_line(line)
            row = proposed.purchase(self.list_hash, n, line)
            if n in self.exact:
                status = "already imported"
            elif proposed.skip:
                status = "skipped"
            elif row.fingerprints() & self.similar and not proposed.keep_overlap:
                status = "possible overlap — resolve"
                self.issues.append(n - 1)
            elif not r and (line.error or line.gift != GIFTS[0] or line.kind == "DLC"):
                status = line.error or "confirm gift / DLC"
                self.issues.append(n - 1)
            else:
                status = ("create entry" if proposed.create else
                          f"link #{proposed.game_id}" if proposed.game_id else "unlinked")
                if proposed.parent_id:
                    status += f"; parent #{proposed.parent_id}"
                if proposed.keep_overlap:
                    status += "; keep occurrence"
                ready.append(row)
            annotations = f" · {row.annotations}" if row.annotations else ""
            labels.append(ListItem(Label(
                f"{n}. {row.title} · {php(row.cents)} · {row.gift}/{row.kind} · {status}{annotations}",
                markup=False,
            )))
        await entries.extend(labels)
        entries.index = index
        self.ready = len(ready)
        self.query_one("#import", Button).label = f"Import {self.ready} purchases"
        self.query_one("#purchase-totals", Static).update(
            f"Ready: {self.ready} · Needs review: {len(self.issues)} · Already imported: {len(self.exact)}\n"
            f"{spending_text(spending(ready))}"
        )

    def on_list_view_selected(self, event: ListView.Selected):
        event.stop()
        index = event.list_view.index
        n = index + 1
        if n in self.exact:
            self.query_one("#error", Static).update("This occurrence was already imported.")
            return
        line = self.lines[index]

        async def edited(resolution):
            if resolution is not None:
                self.resolutions[n] = resolution
                self.query_one("#error", Static).update("")
                await self.refresh_rows(index)

        self.app.push_screen(PurchaseEditor(
            self.resolutions.get(n, Resolution.from_line(line)), line,
            self.games, self.similar, self.list_hash, n,
        ), edited)

    def on_button_pressed(self, event: Button.Pressed):
        key = event.button.id
        if key == "cancel":
            self.dismiss(None)
            return
        if key == "next-issue":
            if self.issues:
                rows = self.query_one(Entries)
                rows.index = next((i for i in self.issues if rows.index is None or i > rows.index), self.issues[0])
                rows.focus()
            else:
                self.query_one("#error", Static).update("No rows need review.")
            return
        if self.issues:
            self.query_one("#error", Static).update(f"Row {self.issues[0] + 1}: edit and confirm, or skip.")
        elif not self.ready:
            self.dismiss(0)
        else:
            self.app.push_screen(Confirm(f"Import {self.ready} purchases?"),
                                 lambda ok: self.commit() if ok else None)

    def commit(self):
        try:
            count = self.store.import_purchases(self.text, self.resolutions, self.backups)
        except LOCAL_ERRORS as error:
            self.query_one("#error", Static).update(
                str(error) if isinstance(error, ValueError)
                else "Import failed; no rows were added. Check database and backup access."
            )
        else:
            self.dismiss(count)


class Choices(Dialog):
    AUTO_FOCUS = "#choices"

    def __init__(self, title, options):
        super().__init__()
        self.title_text, self.options = title, options

    def compose(self):
        yield Static(self.title_text, classes="heading")
        yield Entries(*(ListItem(Label(label, markup=False)) for _, label in self.options), id="choices")
        yield Static("↑/↓ or j/k: move · Enter: choose · Esc: back", classes="hint")

    def on_list_view_selected(self, event: ListView.Selected):
        event.stop()
        self.dismiss(self.options[event.index][0])


class Details(Dialog):
    AUTO_FOCUS = "#close"

    def __init__(self, game, description):
        super().__init__()
        self.game, self.description = game, description

    def compose(self):
        yield Static(Text(self.game.title, no_wrap=True, overflow="ellipsis"), classes="heading")
        with VerticalScroll():
            yield Static(self.description, markup=False)
        with Horizontal(classes="actions"):
            yield Button("Edit", id="edit")
            yield Button("Remove from Backlog" if self.game.backlog else "Add to Backlog", id="membership")
            yield Button("Mark Completed", id="complete", disabled=self.game.status == "Completed")
            yield Button("Back", id="close")
        yield Static("Tab / Shift+Tab: focus · Enter: activate · Esc: back", classes="hint")

    def on_button_pressed(self, event: Button.Pressed):
        self.dismiss(event.button.id)


class BacklogApp(App):
    TITLE = "ame-backlog"
    CSS = """
    Screen { padding: 1 2; }
    Static, .actions { height: auto; }
    .actions { margin-top: 1; }
    .heading { text-style: bold; }
    .hint { color: $text-muted; }
    Button { border: none; width: auto; min-width: 0; height: 1; padding: 0 1; margin-right: 1; }
    #backlog, #library, #installed { width: 16; }
    #wordmark { border-bottom: solid $primary; }
    #wordmark.banner { height: 7; }
    #wordmark:dark { border-bottom: solid #6495ed; }
    #wordmark.banner:dark, Button.active-view:dark, Button:focus:dark { color: #6495ed; }
    #wordmark:ansi { border-bottom: solid $primary; }
    #wordmark.banner:ansi, Button.active-view:ansi, Button:focus:ansi { color: $foreground; }
    Button.active-view { text-style: bold; }
    Button:focus { text-style: bold underline reverse; }
    Entries { height: 1fr; border: tall $border-blurred; padding: 0 1; }
    Entries:focus { border: tall $primary; }
    Entries:focus:dark { border: tall #6495ed; }
    Entries:focus:ansi { border: tall $primary; }
    Entries:focus > ListItem.-highlight { text-style: bold underline; }
    Input:focus, TextArea:focus { border: double $primary; }
    Input:focus:dark, TextArea:focus:dark { border: double #6495ed; }
    Input:focus:ansi, TextArea:focus:ansi { border: double $primary; }
    #columns { padding-left: 2; }
    #message { min-height: 1; text-style: bold; max-height: 3; }
    #query { display: none; }
    Dialog { padding: 1 2; background: $surface; }
    TextArea { height: 5; }
    #purchase-rows { height: 1fr; }
    #purchase-totals, #error, #matches { height: auto; }
    """
    BINDINGS = [
        ("tab", "focus_next", "Next control"),
        ("escape", "back", "Back"), ("slash", "search", "Search"),
        ("question_mark", "help", "Help"), ("l", "switch_view", "Library/Backlog"),
        ("n", "new", "New"), ("e", "edit", "Edit"), ("b", "membership", "Queue"),
        ("h", "hide", "Hide/Show"), ("d", "delete", "Delete"),
        ("f", "filters", "Filters"), ("p", "pick", "Pick"), ("i", "pick_installed", "Pick installed"),
        ("f6", "purchases", "Import purchases"), ("ctrl+t", "spending", "Spending"),
        ("f7", "steam_sync", "Steam sync"), ("f8", "scan_installs", "Scan installs"),
        ("ctrl+b", "backup", "Backup"), ("ctrl+r", "restore", "Restore"),
    ]

    def __init__(self, store: Store, preferences: Path | None, backups: Path | None,
                 *, steam_transport=https_get, scan_home=None):
        super().__init__()
        self.store, self.preferences, self.backups = store, preferences, backups
        self.filters = load_filters(preferences) if preferences is not None else Filters()
        self.view = "Backlog"
        self.games: list[Game] = []
        self.steam_transport, self.scan_home = steam_transport, scan_home
        self.steam_busy = False

    def compose(self) -> ComposeResult:
        yield Static("ame-backlog", id="wordmark", classes="heading", markup=False)
        yield Static("Fictional demo · Session resets on exit" if self.store.memory else "Local library",
                     classes="hint")
        yield Static("", id="summary", classes="heading", markup=False)
        with Horizontal(classes="actions"):
            for name in ("Backlog", "Library", "Installed"):
                yield Button(name, id=name.lower())
        with Horizontal(classes="actions"):
            for key, label in (("actions", "Actions"), ("search", "Search /"), ("add", "Add game"),
                               ("filter", "Filter"), ("sort", "Sort"), ("clear", "Clear filters")):
                yield Button(label, id=key)
        yield Static("", id="criteria", classes="hint", markup=False)
        yield Input(value=self.filters.query, placeholder="Search title or notes; Enter to apply", id="query")
        yield Static("", id="columns", classes="heading", markup=False)
        yield Entries(id="entries")
        yield Static("", id="empty", markup=False)
        with Horizontal(id="empty-actions", classes="actions"):
            yield Button("Choose from Library", id="choose")
        yield Static("", id="message", markup=False)
        yield Static("↑/↓ or j/k Move · Enter Details · Tab Controls · / Search · ? Help", classes="hint")

    async def on_mount(self):
        await self.reload_list()
        self.focus_list()

    def row(self, title, status, install, terminal_width):
        width = max(12, terminal_width - 9 - 20 - 11)
        row = Text(" ".join(title.split()), no_wrap=True, overflow="ellipsis")
        row.truncate(width - 2, pad=True)
        row.append(f"  {status:<20}{install}")
        return row

    def on_resize(self, event: events.Resize):
        if self.query("#wordmark"):
            self.render_columns(event.size)

    def render_columns(self, size):
        mark = self.query_one("#wordmark", Static)
        wide = size.width >= BANNER_WIDTH + 4 and size.height >= 30
        mark.update(Text(BANNER if wide else "ame-backlog", no_wrap=True, overflow="crop"))
        mark.set_class(wide, "banner")
        self.query_one("#columns", Static).update(self.row("GAME", "STATUS", "INSTALL", size.width))
        for label, g in zip(self.query_one("#entries", Entries).query(Label), self.games):
            label.update(self.row(g.title + (" [hidden]" if g.hidden else ""), g.status,
                                  g.effective_install, size.width))

    def focus_list(self):
        key = "#entries" if self.games else "#clear" if self.filtering else (
            "#choose" if self.view == "Backlog" else "#actions")
        self.query_one(key).focus()

    @property
    def filtering(self):
        return self.filters != Filters(sort=self.filters.sort)

    async def reload_list(self, selected=None):
        entries = self.query_one("#entries", Entries)
        if selected is None and (game := self.current()):
            selected = game.id
        self.games = self.store.list(self.filters, backlog=self.view == "Backlog")
        if self.view == "Installed":
            self.games = [game for game in self.games if game.effective_install == "Installed"]
        await entries.clear()
        if self.games:
            await entries.extend(ListItem(Label("", markup=False)) for _ in self.games)
            entries.index = next((i for i, g in enumerate(self.games) if g.id == selected), 0)
        f = self.filters
        self.query_one("#summary", Static).update(f"{self.view} / {len(self.games)} games")
        active = [f"{label}: {value}" for label, value in (
            ("Source", f.source), ("Status", f.status), ("Backlog", f.membership),
            ("Install", f.install), ("Type", f.kind)) if value != "Any"]
        if f.query:
            active.append(f"Search: {f.query[:24]}")
        if f.show_hidden:
            active.append("Hidden shown")
        self.query_one("#criteria", Static).update(" · ".join([f"Sort: {f.sort}", *active]))
        for name in ("Backlog", "Library", "Installed"):
            button = self.query_one(f"#{name.lower()}", Button)
            button.label = Text(f"[{name}]" if name == self.view else name)
            button.set_class(name == self.view, "active-view")
        self.query_one("#clear").display = self.filtering
        entries.display = self.query_one("#columns").display = bool(self.games)
        empty = self.query_one("#empty", Static)
        empty.display = not self.games
        empty.update("No matches in this view. Clear filters to see more games." if self.filtering else {
            "Backlog": "Backlog is empty. Choose from Library to start.",
            "Library": "Library is empty. Add a game to get started.",
            "Installed": "No games are confirmed installed. Use Actions to detect installs.",
        }[self.view])
        self.query_one("#empty-actions").display = not self.games and self.view == "Backlog" and not self.filtering
        self.render_columns(self.size)

    def say(self, text):
        self.query_one("#message", Static).update(text)

    def current(self):
        index = self.query_one("#entries", Entries).index
        return self.games[index] if index is not None and 0 <= index < len(self.games) else None

    async def on_list_view_selected(self, event: ListView.Selected):
        if event.list_view.id != "entries":
            return
        if g := self.current():
            self.show_details(g)

    def show_details(self, g):
        steam = ""
        if g.appid is not None:
            presence = {"Returned": "Previously observed on Steam", "Unknown": "Ownership unknown",
                        "Not returned": "Legacy omission (ownership unknown)"}[g.presence]
            steam = (f"\nApp ID {g.appid} · {presence} · Steam minutes: "
                     f"{g.steam_minutes if g.steam_minutes is not None else 'unknown'}"
                     f"\nLast scan evidence: {g.detected_path or 'unknown'}")
        description = (f"{g.source} / {g.kind} · {g.status} · Backlog: {'yes' if g.backlog else 'no'}"
                       f"\nRating: {g.rating or '—'} · Manual hours: {g.hours if g.hours is not None else '—'}"
                       f"\nInstall: {g.effective_install} · Last completion: {g.completed or '—'}"
                       f"\nManual install: {g.install} {g.path}{steam}"
                       f"\nLinked personal spend: {php(self.store.prices().get(g.id))}"
                       f"\n\nNotes\n{g.notes or 'No notes yet.'}")

        async def chosen(key):
            if key == "edit":
                self.push_screen(Editor(self.store, g), self.saved)
            elif key == "membership":
                await self.change_membership(g)
            elif key == "complete":
                await self.apply_change(lambda: self.store.save(replace(g, status="Completed")),
                                        "Completed. Still available in Library.")

        self.push_screen(Details(g, description), chosen)

    async def action_switch_view(self):
        await self.switch_view("Library" if self.view == "Backlog" else "Backlog")

    async def switch_view(self, view):
        self.view = view
        self.say("")
        await self.reload_list()
        self.focus_list()

    async def on_button_pressed(self, event: Button.Pressed):
        if self.screen is not self.screen_stack[0]:
            return
        key = event.button.id
        if key in ("backlog", "library", "installed", "choose"):
            await self.switch_view("Library" if key == "choose" else key.title())
        elif key == "clear":
            await self.apply_filters(Filters(sort=self.filters.sort), "Filters cleared.")
        elif key == "search":
            self.action_search()
        elif key == "add":
            self.action_new(open_library=True)
        elif key == "filter":
            self.action_filters()
        elif key == "sort":
            self.action_sort()
        elif key == "actions":
            self.action_menu()

    def action_menu(self):
        options = (
            ("purchases", "Import purchases  ·  F6"), ("spending", "Spending  ·  Ctrl+T"),
            ("stats", "Library statistics"), ("pick", "Pick from Backlog  ·  P"),
            ("pick_installed", "Pick installed from Backlog  ·  I"),
            ("hide", "Hide or show selected entry  ·  H"), ("delete", "Delete selected entry  ·  D"),
            ("steam_sync", "Sync Steam library  ·  F7"), ("scan_installs", "Detect installations  ·  F8"),
            ("backup", "Create backup  ·  Ctrl+B"), ("restore", "Restore snapshot  ·  Ctrl+R"),
            ("help", "Keyboard help  ·  ?"),
        )
        self.push_screen(Choices("Actions", options),
                         lambda action: getattr(self, f"action_{action}")() if action else None)

    def action_sort(self):
        async def chosen(value):
            if value:
                await self.apply_filters(replace(self.filters, sort=value), f"Sorted by {value.lower()}.")
        self.push_screen(Choices("Sort games", [(value, value + ("  (current)" if value == self.filters.sort else ""))
                                               for value in SORTS]), chosen)

    def action_search(self):
        search = self.query_one("#query", Input)
        search.display = True
        search.focus()

    def action_back(self):
        search = self.query_one("#query", Input)
        search.display = False
        search.value = self.filters.query
        self.focus_list()
        self.say("")

    async def on_input_submitted(self, event: Input.Submitted):
        event.stop()
        event.input.display = False
        await self.apply_filters(replace(self.filters, query=event.value.strip()))

    async def apply_filters(self, filters, message="Filters applied."):
        if filters is not None:
            self.filters = filters
            if self.preferences is not None:
                try:
                    save_filters(self.preferences, filters)
                except OSError:
                    message = "Filters applied for this session; could not save preferences."
            await self.reload_list()
            self.say(message)
            self.focus_list()

    def action_filters(self):
        self.push_screen(FilterDialog(self.filters), self.apply_filters)

    def action_help(self):
        self.push_screen(SteamResult("Keyboard help\n\n"
                 "Arrows or j/k: move · Enter: details · Esc: back · /: search · Tab: next control"
                 "\nL: switch view · N/E: new/edit · B: queue/requeue/remove · H/D: hide/delete"
                 "\nF: filters · P/I: pick/installed-only · Ctrl+B/R: backup/restore · Ctrl+Q: quit"
                 "\nF6: import purchases · Ctrl+T: spending · F7: Steam sync · F8: scan installs"))

    def steam_action_allowed(self):
        if isinstance(self.focused, (Input, TextArea)) or self.steam_busy:
            return False
        if self.backups is None or self.store.memory:
            self.say("Steam sync and install detection are disabled in the fictional demo.")
            return False
        return True

    def action_steam_sync(self):
        if not self.steam_action_allowed():
            return
        account = self.store.steam_account()

        async def request(identity, anchor, key):
            try:
                self.store.verify_account(identity)
                games = await asyncio.to_thread(fetch_owned, identity, anchor, key, self.steam_transport)
                count = self.store.reconcile_steam(identity, games, self.backups)
                observed = self.store.steam_observation()[1]
                return (f"Steam observations saved: {count} non-deleted app(s) returned.\n"
                        f"Observation time: {observed}\n"
                        "Completeness unverified; omitted entries unchanged. "
                        "New entries are in Library, not queued.")
            except SyncError as error:
                return str(error)
            except LOCAL_ERRORS:
                return "Steam sync could not be saved. No changes made; check database and backup access."

        async def finished(text):
            if text is not None:
                await self.reload_list()
                self.push_screen(SteamResult(text))

        self.push_screen(SteamDialog(account, request), finished)

    def action_scan_installs(self):
        if not self.steam_action_allowed():
            return

        async def requested(roots):
            if roots is None:
                return
            self.steam_busy = True
            self.say("Reading Steam installation evidence…")
            try:
                appids = tuple(g.appid for g in self.store.list(Filters(show_hidden=True)) if g.appid)
                evidence = await asyncio.to_thread(scan_installs, self.scan_home or Path.home(), roots, appids)
                count = self.store.record_detection(evidence.paths, self.backups)
                await self.reload_list()
                text = (f"Install evidence for {count} of {len(appids)} linked entries; "
                        "others unknown. Manual overrides are unchanged.\n"
                        f"Accessible roots: {evidence.accessible} · Unavailable: {evidence.unavailable} "
                        f"· Invalid metadata or paths: {evidence.invalid}")
                if evidence.unapproved:
                    paths = "\n".join(str(path) for path in evidence.unapproved[:12])
                    text += (f"\n{len(evidence.unapproved)} unapproved root(s) were not scanned. "
                             f"To scan a trusted path, enter it explicitly with F8:\n{paths}")
            except LOCAL_ERRORS:
                text = "Install evidence could not be saved. No changes made."
            finally:
                self.steam_busy = False
            self.say("")
            self.push_screen(SteamResult(text))

        self.push_screen(ScanDialog(), requested)

    def action_purchases(self):
        if isinstance(self.focused, (Input, TextArea)):
            return

        async def imported(count):
            if count is not None:
                await self.reload_list()
                self.say(f"Imported {count} purchase row(s)." if count else "No new purchase rows.")

        def preview(payload):
            if payload is not None:
                self.push_screen(PurchasePreview(self.store, self.backups, *payload), imported)

        self.push_screen(PurchaseInput(self.backups is not None), preview)

    def action_spending(self):
        self.push_screen(SteamResult(f"Spending (PHP)\n\n{spending_text(self.store.purchase_totals())}"))

    def action_stats(self):
        games = self.store.list(Filters(show_hidden=True))
        visible = [game for game in games if not game.hidden]
        counts = "\n".join(f"{status}: {sum(g.status == status for g in visible)}" for status in STATUSES)
        purchases = self.store.purchases()
        gifts = "\n".join(f"{kind}: {sum(p.gift == kind for p in purchases)}" for kind in GIFTS)
        self.push_screen(SteamResult(
            f"Library statistics\n\nLibrary entries: {len(games)} ({len(games) - len(visible)} hidden)\n"
            f"Visible backlog: {sum(g.backlog for g in visible)}\n"
            f"Visible installed: {sum(g.effective_install == 'Installed' for g in visible)}\n"
            f"{counts}\n\nPurchase occurrences: {len(purchases)}\n{gifts}\n"
            f"{spending_text(spending(purchases))}"
        ))

    async def saved(self, game_id):
        if game_id is not None:
            self.say("Saved. New games appear in the Library until queued.")
            await self.reload_list(game_id)

    def action_new(self, open_library=False):
        async def added(game_id):
            if game_id is not None and open_library:
                self.view = "Library"
            await self.saved(game_id)
            if game_id is not None:
                self.focus_list()
        self.push_screen(Editor(self.store, Game("")), added)

    def action_edit(self):
        if game := self.current():
            self.push_screen(Editor(self.store, game), self.saved)

    async def apply_change(self, operation, message="Change saved."):
        try:
            operation()
        except LOCAL_ERRORS:
            self.say("Operation failed; no change applied.")
        else:
            await self.reload_list()
            self.say(message)
            self.focus_list()

    async def action_membership(self):
        if game := self.current():
            await self.change_membership(game)

    async def change_membership(self, game):
        await self.apply_change(lambda: self.store.set_backlog(game, not game.backlog),
                                "Removed from Backlog." if game.backlog else "Added to Backlog.")

    def confirm_change(self, prompt, operation):
        async def confirmed(ok):
            if ok:
                await self.apply_change(operation)
        self.push_screen(Confirm(prompt), confirmed)

    def action_hide(self):
        if game := self.current():
            verb = "Show" if game.hidden else "Hide"
            self.confirm_change(f"{verb} this entry?", lambda: self.store.save(
                replace(game, hidden=1 - game.hidden)))

    def action_delete(self):
        if game := self.current():
            self.confirm_change("Delete this entry? Purchases are kept, with its links removed.",
                                lambda: self.store.delete(game.id))

    def action_pick(self, installed_only=False):
        game = self.store.pick(installed_only=installed_only)
        if game:
            self.show_details(game)
        else:
            self.say("No eligible installed backlog entries. Try Pick from Backlog." if installed_only
                     else "No eligible backlog entries. Queue an unfinished game from Library.")

    def action_pick_installed(self):
        self.action_pick(installed_only=True)

    def action_backup(self):
        if self.backups is None:
            self.say("File operations are disabled in the fictional demo.")
            return
        try:
            self.say(f"Backup saved: {self.store.backup(self.backups)}")
        except LOCAL_ERRORS:
            self.say("Could not save backup.")

    def action_restore(self):
        if self.backups is None:
            self.say("File operations are disabled in the fictional demo.")
            return

        def choose(path):
            if not path:
                return

            async def confirmed(ok):
                if not ok:
                    return
                try:
                    recovery = self.store.restore(Path(path).expanduser(), self.backups)
                except LOCAL_ERRORS:
                    self.say("Restore failed; library unchanged.")
                else:
                    await self.reload_list()
                    self.say(f"Restored. Recovery saved: {recovery}")
                    self.focus_list()

            self.push_screen(Confirm("Replace the library with this snapshot?"), confirmed)

        self.push_screen(RestoreDialog(), choose)
