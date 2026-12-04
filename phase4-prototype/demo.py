"""Throwaway Phase 4 design prototype. Fictional, in memory, independent of ame_backlog."""

import re
from copy import deepcopy
from dataclasses import dataclass
from decimal import Decimal
from random import choice

from rich.text import Text
from textual.app import App
from textual.binding import Binding
from textual.containers import Horizontal
from textual.screen import Screen
from textual.widgets import Button, Input, OptionList, Static, TextArea
from textual.widgets.option_list import Option


BANNER = r"""                        _                _         _
   __ _ _ __ ___   ___  | |__   __ _  ___| | __    | | ___   __ _   _ __ ___   __ _ _ __   __ _  __ _  ___ _ __
  / _` | '_ ` _ \ / _ \ | '_ \ / _` |/ __| |/ /____| |/ _ \ / _` | | '_ ` _ \ / _` | '_ \ / _` |/ _` |/ _ \ '__|
 | (_| | | | | | |  __/ | |_) | (_| | (__|   <_____| | (_) | (_| | | | | | | | (_| | | | | (_| | (_| |  __/ |
  \__,_|_| |_| |_|\___| |_.__/ \__,_|\___|_|\_\    |_|\___/ \__, | |_| |_| |_|\__,_|_| |_|\__,_|\__, |\___|_|
                                                            |___/                               |___/"""
BANNER_WIDTH = max(map(len, BANNER.splitlines()))
TXT_FIXTURE = "Cloud Lantern - 84.50\nCloud Lantarn - 32\nPaper Observatory - 120"
STATUSES = ("Unplayed", "In progress", "Completed")
SORT_MODES = ("Title A–Z", "Title Z–A", "Status")
STATUS_WIDTH, INSTALL_WIDTH = 13, 11


@dataclass
class Game:
    title: str
    backlog: bool = False
    status: str = "Unplayed"
    install: str = "Unknown"
    notes: str = ""


class Rows(OptionList):
    BINDINGS = [("j", "cursor_down"), ("k", "cursor_up")]


def line(text, id=None, classes=None):
    return Static(text, id=id, classes=classes, markup=False)


def buttons(*items):
    return Horizontal(*(Button(label, id=key) for key, label in items), classes="actions")


class Page(Screen):
    BINDINGS = [Binding("escape", "back", priority=True, show=False)]
    title_text = ""
    hint = "Tab / Shift+Tab  Focus   •   Enter  Activate   •   Esc  Back"

    def compose(self):
        yield line(self.title_text, classes="heading")
        yield from self.body()
        yield line("", id="feedback", classes="feedback")
        yield line(self.hint, classes="hint")

    def say(self, text):
        self.query_one("#feedback", Static).update(text)

    def action_back(self):
        self.app.pop_screen()

    def on_button_pressed(self, event: Button.Pressed):
        event.stop()
        if event.button.id == "back":
            self.action_back()
        else:
            self.act(event.button.id)


class Home(Page):
    AUTO_FOCUS = "#games"
    BINDINGS = [
        ("slash", "search"), ("question_mark", "help"), ("f6", "purchases"),
        ("f7", "sync"), ("f8", "detect"), ("ctrl+t", "spending"),
        ("ctrl+b", "backup"), ("ctrl+r", "restore"), ("l", "library"),
    ]
    hint = "↑/↓ or j/k Move  •  Enter Details  •  Tab Controls  •  / Search  •  ? Help"

    def __init__(self):
        super().__init__()
        self.view = "backlog"
        self.filter = ""
        self.status_filter = "All"
        self.sort_mode = SORT_MODES[0]
        self.visible_game_ids = []

    @property
    def filtering(self):
        return bool(self.filter) or self.status_filter != "All"

    def compose(self):
        yield line("ame-backlog", id="wordmark", classes="heading")
        yield line("FICTIONAL PROTOTYPE  /  Session resets on exit", classes="eyebrow")
        yield line("", id="view-title", classes="heading")
        yield buttons(("backlog", "Backlog"), ("library", "Library"), ("installed", "Installed"))
        yield buttons(("actions", "Actions"), ("search", "Search /"), ("add", "Add game"),
                      ("filter", "Filter"), ("sort", "Sort"), ("clear", "Clear filters"))
        yield line("", id="criteria", classes="hint")
        yield line("", id="columns")
        yield Rows(id="games")
        yield line("", id="empty")
        yield buttons(("choose", "Choose from Library"))
        yield line("Opening fictional library…", id="feedback", classes="feedback")
        yield line(self.hint, classes="hint")

    def on_mount(self):
        self.reload()

    def on_resize(self):
        if not self.is_mounted:
            return
        wordmark = self.query_one("#wordmark", Static)
        # Leave room for the controls, status and at least eight visible rows.
        wide = self.app.size.width >= BANNER_WIDTH + 4 and self.app.size.height >= 30
        wordmark.update(Text(BANNER if wide else "ame-backlog", no_wrap=True, overflow="crop"))
        wordmark.set_class(wide, "banner")
        games = self.query_one("#games", Rows)
        for i in self.visible_game_ids:
            g = self.app.games[i]
            games.replace_option_prompt(str(i), self.row(g.title, g.status, g.install))
        self.update_columns()

    def row(self, title, status, install):
        # Four screen padding cells, four list border/padding cells, one scrollbar cell.
        title_width = max(12, self.app.size.width - 9 - STATUS_WIDTH - INSTALL_WIDTH)
        text = Text(title, no_wrap=True, overflow="ellipsis")
        text.truncate(title_width - 2, pad=True)
        text.append(f"  {status:<{STATUS_WIDTH}}{install:<{INSTALL_WIDTH}}")
        return text

    def update_columns(self):
        self.query_one("#columns", Static).update(self.row("GAME", "STATUS", "INSTALL"))

    def reload(self, message=None, *, select=None):
        games = self.query_one("#games", Rows)
        old = games.highlighted_option
        key = str(select) if select is not None else old.id if old else None
        needle = self.filter.casefold()

        def sort_key(i):
            game = self.app.games[i]
            status_order = STATUSES.index(game.status) if self.sort_mode == "Status" else 0
            return status_order, game.title.casefold()

        self.visible_game_ids = sorted(
            (i for i, game in enumerate(self.app.games)
             if (self.view == "library" or (game.backlog if self.view == "backlog" else game.install == "Installed"))
             and (self.status_filter == "All" or game.status == self.status_filter)
             and needle in f"{game.title} {game.notes}".casefold()),
            key=sort_key, reverse=self.sort_mode == SORT_MODES[1],
        )
        games.clear_options()
        for i in self.visible_game_ids:
            g = self.app.games[i]
            games.add_option(Option(self.row(g.title, g.status, g.install), id=str(i)))
        self.update_columns()
        if self.visible_game_ids:
            games.highlighted = next((j for j, i in enumerate(self.visible_game_ids) if str(i) == key), 0)
        self.query_one("#view-title", Static).update(f"{self.view.title()}  /  {len(self.visible_game_ids)} games")
        search = Text(self.filter)
        search.truncate(22, overflow="ellipsis")
        criteria = f"Status: {self.status_filter}  •  Sort: {self.sort_mode}"
        if self.filter:
            criteria += f'  •  Search: "{search.plain}"'
        self.query_one("#criteria", Static).update(criteria)
        for view in ("backlog", "library", "installed"):
            active = self.view == view
            button = self.query_one(f"#{view}", Button)
            button.label = Text(f"[{view.title()}]" if active else view.title())
            button.set_class(active, "active-view")
        empty = not self.visible_game_ids
        self.query_one("#empty", Static).display = empty
        self.query_one("#empty", Static).update(
            "No matches in this view. Clear filters to see all games here." if self.filtering
            else {"backlog": "Backlog is empty. Pick a game from Library to get started.",
                  "library": "Library is empty. Try the fictional sync from Actions.",
                  "installed": "No games are confirmed installed. Try detection from Actions."}[self.view]
        )
        self.query_one("#clear").display = self.filtering
        self.query_one("#choose").parent.display = empty and not self.filtering and self.view == "backlog"
        self.query_one("#columns").display = games.display = not empty
        if message is not None:
            self.say(message)

    def focus_content(self):
        target = "#games" if self.visible_game_ids else "#clear" if self.filtering else (
            "#choose" if self.view == "backlog" else "#actions"
        )
        self.query_one(target).focus()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected):
        self.app.push_screen(Detail(int(event.option_id)))

    def action_back(self):
        if self.filtering:
            self.act("clear")
        elif self.view != "backlog":
            self.act("backlog")
        else:
            self.focus_content()

    def action_search(self):
        self.act("search")

    def action_help(self):
        self.act("help")

    def action_purchases(self):
        self.act("purchases")

    def action_sync(self):
        self.act("sync")

    def action_detect(self):
        self.act("detect")

    def action_spending(self):
        self.act("spending")

    def action_backup(self):
        self.act("backup")

    def action_restore(self):
        self.act("restore")

    def action_library(self):
        self.act("library" if self.view != "library" else "backlog")

    def act(self, key):
        if key in ("backlog", "library", "installed", "choose", "clear"):
            if key == "clear":
                self.filter = ""
                self.status_filter = "All"
            else:
                self.view = "library" if key == "choose" else key
            self.reload("Filters cleared." if key == "clear" else "")
            self.focus_content()
        elif key == "search":
            self.app.push_screen(Search())
        elif key == "add":
            self.app.push_screen(GameEdit())
        elif key in ("filter", "sort"):
            self.app.push_screen(ListSetting(key))
        elif key == "actions":
            self.app.push_screen(Menu())
        elif key == "purchases":
            self.app.push_screen(PurchaseSource())
        elif key == "spending":
            purchases = self.app.purchases
            total = sum(amount for _, amount in purchases)
            self.app.push_screen(Notice("Spending", f"Personal spending   PHP {total:,.2f}\n"
                                        f"Imported purchases  {len(purchases)}\n\nAll time · Fictional session only"))
        elif key == "backup":
            self.app.push_screen(Confirm("Back up session?", "Make an in-memory copy of games and purchases.",
                                         "Create backup", self.app.backup))
        elif key == "restore":
            if self.app.snapshot is None:
                self.app.push_screen(Notice("No backup yet", "Create a session backup from Actions, then try again."))
            else:
                self.app.push_screen(Confirm("Restore the session backup?",
                                             "Replace games and purchases with the fictional backup.\n"
                                             "The current state becomes the recovery backup.",
                                             "Restore backup", self.app.restore))
        elif key in ("sync", "detect"):
            self.app.push_screen(Simulation(key))
        elif key in ("pick", "pick-installed"):
            candidates = [i for i, g in enumerate(self.app.games) if g.backlog
                          and (key == "pick" or g.install == "Installed")]
            self.app.push_screen(Detail(choice(candidates)) if candidates else Notice(
                "No eligible games", "Add an unfinished game to Backlog or try Pick from Backlog."))
        elif key == "help":
            self.app.push_screen(Notice("Keyboard help",
                "↑/↓ or j/k       Move through a list\n"
                "Enter            Open or activate the focused item\n"
                "Tab / Shift+Tab  Move focus (underlined); [brackets] mark the active view\n"
                "Esc              Go back or cancel\n"
                "/                Search titles and notes\n"
                "F6 / F7 / F8     Purchases / Simulated sync / Simulated detection\n"
                "Ctrl+T           Spending\n"
                "Ctrl+B / Ctrl+R  Session backup / restore\n"
                "Ctrl+Q           Quit (discards the fictional session)"))


class Search(Page):
    title_text = "Search titles and notes"
    AUTO_FOCUS = "#query"

    def body(self):
        yield line("Apply a search across all three views. Leave blank to clear it.")
        yield Input(self.app.home.filter, id="query", max_length=42)
        yield buttons(("apply", "Apply search"), ("back", "Cancel"))

    def on_input_submitted(self):
        self.act("apply")

    def act(self, key):
        self.app.home.filter = self.query_one(Input).value.strip()
        self.app.home.reload("")
        self.app.pop_screen()
        self.app.home.focus_content()


class ListSetting(Page):
    AUTO_FOCUS = "#choices"

    def __init__(self, kind):
        super().__init__()
        self.is_filter = kind == "filter"
        self.title_text = "Filter by status" if self.is_filter else "Sort games"
        self.choices = ("All", *STATUSES) if self.is_filter else SORT_MODES

    def body(self):
        home = self.app.home
        current = home.status_filter if self.is_filter else home.sort_mode
        yield line("Applies to Backlog, Library, and Installed.")
        yield Rows(*(Text(f"{value}  (current)" if value == current else value)
                     for value in self.choices), id="choices")
        yield buttons(("back", "Cancel"))

    def on_mount(self):
        home = self.app.home
        current = home.status_filter if self.is_filter else home.sort_mode
        self.query_one("#choices", Rows).highlighted = self.choices.index(current)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected):
        home = self.app.home
        value = self.choices[event.option_index]
        if self.is_filter:
            home.status_filter = value
            message = "Status filter cleared." if value == "All" else f"Status filter: {value}."
        else:
            home.sort_mode = value
            message = f"Sorted by {value.lower()}."
        self.app.pop_screen()
        home.reload(message)
        home.focus_content()


class Menu(Page):
    title_text = "Actions"
    AUTO_FOCUS = "#menu"

    def body(self):
        yield Rows(*(Option(label, id=key) for key, label in (
            ("purchases", "Import purchases     F6"),
            ("spending", "Spending             Ctrl+T"),
            ("pick", "Pick from Backlog"),
            ("pick-installed", "Pick installed from Backlog"),
            ("backup", "Back up session      Ctrl+B"),
            ("restore", "Restore session      Ctrl+R"),
            ("sync", "Simulate Steam sync  F7"),
            ("detect", "Simulate detection   F8"),
            ("help", "Keyboard help        ?"),
        )), id="menu")
        yield buttons(("back", "Back"))

    def on_option_list_option_selected(self, event: OptionList.OptionSelected):
        self.app.home.act(event.option_id)


class Notice(Page):
    AUTO_FOCUS = "#back"

    def __init__(self, title, message):
        super().__init__()
        self.title_text, self.message = title, message

    def body(self):
        yield line(self.message, classes="body-copy")
        yield buttons(("back", "Close"))


class Confirm(Notice):
    def __init__(self, title, message, label, confirm):
        super().__init__(title, message)
        self.label, self.confirm = label, confirm

    def body(self):
        yield line(self.message, classes="body-copy")
        yield buttons(("back", "Cancel"), ("confirm", self.label))

    def act(self, key):
        self.app.pop_screen()
        self.confirm()


class Detail(Page):
    AUTO_FOCUS = "#edit"

    def __init__(self, index):
        super().__init__()
        self.index = index

    @property
    def game(self):
        return self.app.games[self.index]

    def compose(self):
        self.title_text = self.game.title
        yield from super().compose()

    def body(self):
        yield line("", id="facts", classes="body-copy")
        yield buttons(("edit", "Edit"), ("queue", "Add to Backlog"),
                      ("complete", "Mark Completed"), ("back", "Back"))

    def on_mount(self):
        self.reload()

    def reload(self):
        g = self.game
        self.query_one(".heading", Static).update(g.title)
        self.query_one("#facts", Static).update(
            f"Status    {g.status}\nBacklog   {'In Backlog' if g.backlog else 'Not in Backlog'}\n"
            f"Install   {g.install}\n\nNotes\n{g.notes or 'No notes yet.'}"
        )
        self.query_one("#queue", Button).label = "Remove from Backlog" if g.backlog else (
            "Requeue" if g.status == "Completed" else "Add to Backlog"
        )
        self.query_one("#complete", Button).disabled = g.status == "Completed"

    def act(self, key):
        g = self.game
        if key == "edit":
            self.app.push_screen(GameEdit(self))
        elif key == "queue":
            g.backlog = not g.backlog
            if g.backlog and g.status == "Completed":
                g.status = "Unplayed"
            message = f"{'Added to' if g.backlog else 'Removed from'} Backlog: {g.title}."
            self.reload()
            self.say(message)
            self.app.home.reload(message)
        elif key == "complete":
            g.backlog, g.status = False, "Completed"
            message = f"Completed: {g.title}. Still available in Library."
            self.reload()
            self.query_one("#back").focus()
            self.say(message)
            self.app.home.reload(message)

    def action_back(self):
        self.app.pop_screen()
        if self.app.screen is self.app.home and not self.app.home.visible_game_ids:
            self.app.home.focus_content()


class GameEdit(Page):
    AUTO_FOCUS = "#title"

    def __init__(self, detail=None):
        super().__init__()
        self.detail = detail
        self.game = detail.game if detail else Game("")
        self.title_text = "Edit game" if detail else "Add game"

    def body(self):
        g = self.game
        if self.detail is None:
            yield line("Add a fictional title to Library. Add it to Backlog from Details.")
        yield line("Title")
        yield Input(g.title, id="title", max_length=96)
        yield line("Notes (optional)")
        yield Input(g.notes, id="notes", max_length=90)
        yield buttons(("save", "Save changes" if self.detail else "Add to Library"), ("back", "Cancel"))

    def values(self):
        return tuple(self.query_one(f"#{key}", Input).value for key in ("title", "notes"))

    def action_back(self):
        g = self.game
        if self.values() == (g.title, g.notes):
            self.app.pop_screen()
        else:
            self.app.push_screen(Confirm("Discard these changes?", "Nothing will be saved.",
                                         "Discard changes", self.app.pop_screen))

    def act(self, key):
        title, notes = (value.strip() for value in self.values())
        if not title:
            self.say("Title is required. Enter a title before saving.")
            self.query_one("#title").focus()
            return
        if any(g is not self.game and g.title.casefold() == title.casefold() for g in self.app.games):
            self.say("That title is already in Library. Enter a different title.")
            self.query_one("#title").focus()
            return
        self.game.title, self.game.notes = title, notes
        if self.detail is None:
            home = self.app.home
            self.app.games.append(self.game)
            home.view = "library"
            message = f"Added {title} to Library."
            if ((home.filter.casefold() not in f"{title} {notes}".casefold())
                    or home.status_filter not in ("All", self.game.status)):
                home.filter, home.status_filter = "", "All"
                message = "Game added to Library. Filters cleared to show it."
            self.app.pop_screen()
            home.reload(message, select=len(self.app.games) - 1)
            home.focus_content()
            return
        self.detail.reload()
        self.detail.say("Game saved.")
        self.app.home.reload(f"Saved {title}.")
        self.app.pop_screen()


class PurchaseSource(Page):
    title_text = "Import purchases  /  Choose source"
    AUTO_FOCUS = "#paste"

    def body(self):
        yield line("Paste text", classes="subheading")
        yield line("Use fictional rows only: Game title - 12.50 (PHP), one purchase per line.")
        yield TextArea("", id="paste", show_line_numbers=False, tab_behavior="focus")
        yield buttons(("preview", "Preview paste"))
        yield line("Open TXT file", classes="subheading")
        yield line("Use the built-in sample-purchases.txt fixture. No files are opened.")
        yield buttons(("fixture", "Preview sample TXT"), ("back", "Cancel"))

    def act(self, key):
        raw = TXT_FIXTURE if key == "fixture" else self.query_one("#paste", TextArea).text
        rows = [row.strip() for row in raw.splitlines() if row.strip()]
        if not rows:
            self.say("Paste at least one fictional purchase, or choose Preview sample TXT.")
            self.query_one("#paste").focus()
            return
        self.say("")
        self.app.push_screen(Preview(rows, "sample-purchases.txt" if key == "fixture" else "Pasted text"))

    def action_back(self):
        if self.query_one("#paste", TextArea).text.strip():
            self.app.push_screen(Confirm("Discard pasted text?", "Nothing has been imported.",
                                         "Discard paste", self.app.pop_screen))
        else:
            super().action_back()


class Preview(Page):
    AUTO_FOCUS = "#purchase-rows"
    hint = "↑/↓ or j/k  Move   •   Enter  Edit row   •   Tab  Controls   •   Esc  Cancel import"

    def __init__(self, rows, source):
        super().__init__()
        self.title_text = "Purchase preview"
        self.source = source
        self.rows = rows
        self.skipped = set()
        self.unlinked = set()

    def body(self):
        yield line(f"{self.source}  •  Enter on a row to edit or resolve it.")
        yield line("", id="counts", classes="subheading")
        yield Rows(id="purchase-rows")
        yield buttons(("next", "Next issue"), ("import", "Import purchases"), ("back", "Cancel import"))

    def on_mount(self):
        self.reload(0)

    def parse(self, row):
        parts = re.fullmatch(r"(.+?)\s+-\s+(?:PHP\s+)?(\d{1,7}(?:\.\d{1,2})?)", row.strip())
        return (parts[1].strip(), Decimal(parts[2])) if parts and parts[1].strip() else None

    def statuses(self):
        key = lambda p: (p[0].casefold(), p[1])
        previous = {key(p) for p in self.app.purchases}
        titles = {g.title.casefold() for g in self.app.games}
        ready = set()
        for i, row in enumerate(self.rows):
            p = self.parse(row)
            if i in self.skipped:
                yield "Skipped"
            elif p is None:
                yield "Fix format"
            elif key(p) in previous:
                yield "Already imported"
            elif key(p) in ready:
                yield "Duplicate in preview"
            elif p[0].casefold() not in titles and i not in self.unlinked:
                yield "Needs match"
            else:
                ready.add(key(p))
                yield "Ready"

    def reload(self, current):
        statuses = list(self.statuses())
        self.ready = statuses.count("Ready")
        self.issues = [i for i, status in enumerate(statuses) if status not in ("Ready", "Skipped")]
        rows = self.query_one("#purchase-rows", Rows)
        rows.clear_options()
        for i, (row, status) in enumerate(zip(self.rows, statuses)):
            rows.add_option(Text(f"{i+1:>2}  {status:<22} {row}", overflow="ellipsis", no_wrap=True))
        rows.highlighted = current
        self.query_one("#counts", Static).update(
            f"{self.ready} ready  /  {statuses.count('Needs match')} need match  /  "
            f"{statuses.count('Already imported')} already imported  /  {len(self.skipped)} skipped"
        )
        self.query_one("#import", Button).label = f"Import {self.ready} purchases"
        self.say("Resolve flagged rows before importing." if self.issues else "Nothing has been imported yet.")

    def on_option_list_option_selected(self, event: OptionList.OptionSelected):
        self.edit(event.option_index)

    def edit(self, index):
        self.app.push_screen(RowEdit(self, index))

    def action_back(self):
        self.app.pop_screen()
        self.app.pop_screen()
        self.app.home.say("Import canceled. Spending did not change.")

    def act(self, key):
        if key == "next":
            if not self.issues:
                self.say("No unresolved rows.")
                return
            rows = self.query_one("#purchase-rows", Rows)
            current = rows.highlighted if rows.highlighted is not None else -1
            rows.highlighted = next((i for i in self.issues if i > current), self.issues[0])
            rows.focus()
        elif self.issues:
            self.say("Edit, leave unlinked, or skip every flagged row before importing.")
        elif not self.ready:
            self.say("No ready purchases. Edit a row or cancel the import.")
        else:
            self.app.push_screen(Confirm("Confirm purchase import?",
                                         f"Add {self.ready} purchases to this fictional session.",
                                         f"Confirm import ({self.ready})", self.commit))

    def commit(self):
        self.app.purchases.extend(self.parse(row) for row, status in zip(self.rows, list(self.statuses()))
                                  if status == "Ready")
        self.app.pop_screen()
        self.app.pop_screen()
        self.app.home.say(f"Imported {self.ready} purchases. Open Spending to see the total.")


class RowEdit(Page):
    AUTO_FOCUS = "#row"

    def __init__(self, preview, index):
        super().__init__()
        self.preview, self.index = preview, index
        self.title_text = f"Edit purchase row {index + 1}"

    def body(self):
        yield line("Format: Library title - 12.50. Use an exact title to match a game.")
        yield Input(self.preview.rows[self.index], id="row")
        yield buttons(("save", "Save row"), ("unlinked", "Leave unlinked"),
                      ("skip", "Skip row"), ("back", "Cancel"))

    def action_back(self):
        if self.query_one("#row", Input).value == self.preview.rows[self.index]:
            self.app.pop_screen()
        else:
            self.app.push_screen(Confirm("Discard row edit?", "The preview row will stay as it was.",
                                         "Discard edit", self.app.pop_screen))

    def act(self, key):
        i = self.index
        row = self.query_one("#row", Input).value.strip()
        if key != "skip" and not self.preview.parse(row):
            self.say("Use a title and a PHP amount with up to two decimals, or skip this row.")
            self.query_one("#row").focus()
            return
        self.preview.rows[i] = row
        self.preview.skipped.discard(i)
        self.preview.unlinked.discard(i)
        if key == "skip":
            self.preview.skipped.add(i)
        elif key == "unlinked":
            self.preview.unlinked.add(i)
        self.preview.reload(i)
        self.app.pop_screen()


class Simulation(Page):
    AUTO_FOCUS = "#run"

    def __init__(self, mode):
        super().__init__()
        self.mode = mode
        self.title_text = "Simulate Steam sync" if mode == "sync" else "Simulate install detection"

    def body(self):
        yield line("Fictional fixtures only. No account, network, drives, or files are accessed.", classes="body-copy")
        yield buttons(("run", "Run sample"), ("fail", "Try failure" if self.mode == "sync" else "Try missing drive"),
                      ("back", "Cancel"))

    def act(self, key):
        games = self.app.games
        self.app.pop_screen()
        if self.mode == "sync":
            if key == "fail":
                title, message = "Sync failed", "Fixture response was ambiguous. Nothing changed. Try Run sample."
            else:
                name = "Comet Workshop"
                if not any(g.title == name for g in games):
                    games.append(Game(name))
                title, message = "Sync result", "Observed Comet Workshop. No other games were changed or removed."
        elif key == "fail":
            title, message = "Drive unavailable", "No changes. Unseen installs remain unknown, not uninstalled."
        else:
            count = sum(g.title == "Cloud Lantern" for g in games)
            for g in games:
                if g.title == "Cloud Lantern":
                    g.install = "Installed"
            title, message = "Detection result", f"Confirmed {count} installed from the fixture. Other evidence unchanged."
        self.app.home.reload(message)
        self.app.push_screen(Notice(title, message))


class Demo(App):
    TITLE = "ame-backlog prototype"
    ENABLE_COMMAND_PALETTE = False
    CSS = """
    Screen { background: $background; color: $text; padding: 1 2; }
    Static { height: auto; }
    .heading { text-style: bold; }
    .eyebrow, .hint { color: $text-muted; }
    .subheading { text-style: bold; margin-top: 1; }
    .body-copy { margin: 1 0; }
    #wordmark { border-bottom: solid $primary; }
    #wordmark.banner { height: 7; }
    #wordmark:dark { border-bottom: solid #6495ed; }
    #wordmark.banner:dark { color: #6495ed; }
    #wordmark:ansi { border-bottom: solid $primary; }
    #wordmark.banner:ansi { color: $text; }
    .actions { height: auto; margin: 1 0 0 0; }
    Button { border: none; min-width: 0; width: auto; height: 1; margin-right: 1; padding: 0 1; }
    #backlog, #library, #installed { width: 16; }
    Button.active-view { color: $foreground; text-style: bold; }
    Button:focus { color: $foreground; text-style: bold underline reverse; }
    Button.active-view:dark, Button:focus:dark { color: #6495ed; }
    Button.active-view:ansi, Button:focus:ansi { color: $foreground; }
    #columns { padding-left: 2; text-style: bold; color: $text-muted; }
    Rows { height: 1fr; }
    Rows:focus { border: tall $primary; }
    Rows:focus:dark { border: tall #6495ed; }
    Rows:focus:ansi { border: tall $primary; }
    Rows:focus > .option-list--option-highlighted { text-style: bold underline; }
    Input:focus, TextArea:focus { border: double $primary; }
    Input:focus:dark, TextArea:focus:dark { border: double #6495ed; }
    Input:focus:ansi, TextArea:focus:ansi { border: double $primary; }
    TextArea { height: 7; }
    #empty { margin: 1 0 0 0; }
    .feedback { margin-top: 1; text-style: bold; min-height: 1; }
    Home .feedback { margin-top: 0; }
    """

    def __init__(self):
        super().__init__()
        self.games = [
            Game("Aster Signal", True, "In progress", "Installed", "Finish the observatory chapter."),
            Game("Basalt Post", True),
            Game("Cloud Lantern", notes="Short walking game."),
            Game("Drift Archive", True),
            Game("Evening Kites"),
            Game("Glass Orchard", True, install="Installed"),
            Game("Juniper Relay", True),
            Game("Lumen Coast"),
            Game("Paper Observatory", status="Completed"),
            Game("Rooftop Tides", True),
            Game("Saffron Circuit", True),
            Game("Winter Static", True),
        ]
        self.purchases = [("Paper Observatory", Decimal("120"))]
        self.snapshot = None
        self.home = Home()

    def on_mount(self):
        self.push_screen(self.home)

    def backup(self):
        self.snapshot = deepcopy((self.games, self.purchases))
        self.home.say("Session backup created. No file was written.")
        self.push_screen(Notice("Backup created", "The fictional games and purchases were copied in memory."))

    def restore(self):
        recovery = deepcopy((self.games, self.purchases))
        self.games, self.purchases = deepcopy(self.snapshot)
        self.snapshot = recovery
        self.home.reload("Backup restored. The previous state is now the recovery backup.")
        self.push_screen(Notice("Backup restored", "The previous state is available via Restore session."))


if __name__ == "__main__":
    Demo().run()
