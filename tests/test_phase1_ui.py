"""Drive the installed Textual UI headlessly with fictional data only."""

import os
import unittest
from pathlib import Path

from textual.widgets import Button, Input, ListView, Select, Static

from ame_backlog.cli import demo_store, xdg
from ame_backlog.store import Store
from ame_backlog.ui import BacklogApp, Details, Editor, FilterDialog


class PhaseOneUI(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[1]
        base = Path(os.environ["AME_PHASE1_TEST_ROOT"]).resolve()
        self.assertEqual(base.parent, root)
        self.assertTrue(base.name.startswith(".phase1-check-"))
        for name in ("HOME", "XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME",
                     "XDG_STATE_HOME", "XDG_RUNTIME_DIR", "TMPDIR"):
            self.assertTrue(Path(os.environ[name]).resolve().is_relative_to(base))

    async def test_demo_navigation_and_no_file_operations(self):
        store = demo_store()
        self.addCleanup(store.close)
        app = BacklogApp(store, None, None)
        async with app.run_test(size=(100, 30)) as pilot:
            entries = app.query_one(ListView)
            self.assertEqual(entries.index, 0)
            for key, index in (("down", 1), ("up", 0), ("j", 1), ("k", 0)):
                await pilot.press(key)
                self.assertEqual(entries.index, index, key)
            await pilot.press("enter")
            self.assertIsInstance(app.screen, Details)
            self.assertEqual(app.screen.game.title, "Cloud Orchard Express")
            await pilot.press("escape", "l")
            self.assertEqual(len(app.games), 3)
            await pilot.press("l")
            self.assertEqual(len(app.games), 2)
            for key in ("ctrl+b", "ctrl+r"):
                await pilot.press(key)
                self.assertIn("disabled", str(app.query_one("#message", Static).content))
            await pilot.press("ctrl+q")

    async def test_edit_queue_filter_sort_and_reopen(self):
        data = xdg("XDG_DATA_HOME", ".local/share")
        prefs = xdg("XDG_CONFIG_HOME", ".config") / "filters.json"
        database = data / "library.sqlite3"
        self.assertFalse(database.exists())
        store = Store(database)
        app = BacklogApp(store, prefs, data / "backups")
        try:
            async with app.run_test(size=(100, 35)) as pilot:
                self.assertEqual(app.games, [])
                await pilot.press("n")
                self.assertIsInstance(app.screen, Editor)
                app.screen.query_one("#title", Input).focus()
                await pilot.press(*"Zeta")
                app.screen.query_one("#rating", Input).value = "9"
                app.screen.query_one("#save", Button).focus()
                await pilot.press("enter")
                self.assertEqual(app.games, [])  # new entry isn't queued
                await pilot.press("l")
                self.assertEqual([g.title for g in app.games], ["Zeta"])
                await pilot.press("b", "l")
                self.assertEqual([g.title for g in app.games], ["Zeta"])
                await pilot.press("e")
                app.screen.query_one("#status", Select).value = "Completed"
                app.screen.query_one("#save", Button).focus()
                await pilot.press("enter")
                self.assertEqual(app.games, [])
                await pilot.press("l")
                completed = app.games[0].completed
                self.assertEqual(app.games[0].status, "Completed")
                await pilot.press("b")
                self.assertEqual((app.games[0].status, app.games[0].completed),
                                 ("Not Started", completed))
                await pilot.press("n")
                app.screen.query_one("#title", Input).value = "Alpha"
                app.screen.query_one("#save", Button).focus()
                await pilot.press("enter")
                self.assertEqual([g.title for g in app.games], ["Alpha", "Zeta"])
                await pilot.press("/")
                self.assertTrue(app.query_one("#query", Input).has_focus)
                await pilot.press("z", "e", "enter")
                self.assertEqual([g.title for g in app.games], ["Zeta"])
                await pilot.press("/", "end", "backspace", "backspace", "enter")
                self.assertEqual([g.title for g in app.games], ["Alpha", "Zeta"])
                await pilot.press("f")
                self.assertIsInstance(app.screen, FilterDialog)
                app.screen.query_one("#sort", Select).value = "Rating"
                app.screen.query_one(Button).focus()
                await pilot.press("enter")
                self.assertEqual([g.title for g in app.games], ["Zeta", "Alpha"])
                await pilot.press("f")
                app.screen.query_one("#membership", Select).value = "Yes"
                app.screen.query_one(Button).focus()
                await pilot.press("enter")
                self.assertEqual([g.title for g in app.games], ["Zeta"])
                await pilot.press("ctrl+b", "ctrl+q")
        finally:
            store.close()
        self.assertEqual(len(list((data / "backups").glob("backup-*.json"))), 1)
        fresh = Store(database)
        self.addCleanup(fresh.close)
        reopened = BacklogApp(fresh, prefs, data / "backups")
        async with reopened.run_test(size=(100, 30)) as pilot:
            self.assertEqual([g.title for g in reopened.games], ["Zeta"])
            self.assertEqual((reopened.filters.sort, reopened.filters.membership), ("Rating", "Yes"))
            await pilot.press("ctrl+q")
