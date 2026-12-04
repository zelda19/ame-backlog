"""Production keyboard and rendered-cell checks with fictional fixtures."""

import unittest

from textual import events
from textual.widgets import Button

from ame_backlog.store import Filters, Game, Store
from ame_backlog.ui import BacklogApp, BANNER, Choices, Confirm, Details, Editor, RestoreDialog
from test_phase2 import sandbox


class PhaseFourUI(unittest.IsolatedAsyncioTestCase):
    async def go(self, app, pilot, widget_id):
        for _ in range(16):
            if app.focused and app.focused.id == widget_id:
                await pilot.press("enter")
                await pilot.pause()
                return
            await pilot.press("tab")
        self.fail(f"Could not reach {widget_id} with Tab")

    async def test_layout_and_keyboard(self):
        path = sandbox(self)
        for size in ((80, 24), (140, 36)):
            with self.subTest(size=size):
                store = Store(":memory:")
                self.addCleanup(store.close)
                for n in range(8):
                    store.save(Game(f"Fictional {n} " + "long title " * 7, status="Currently Playing",
                                    backlog=1, install="Installed"))
                library_game = store.save(Game("Fictional unqueued"))
                app = BacklogApp(store, None, None)
                async with app.run_test(size=size) as pilot:
                    await pilot.press("down")
                    selected_id = app.current().id
                    for width, height in (size, (140, 36), (80, 24), size):
                        await pilot.resize_terminal(width, height)
                        await pilot.pause()
                        grid = [row.text for row in app.screen._compositor.render_strips()]
                        text = "\n".join(grid)
                        for label in ("[Backlog]", "Library", "Installed", "Add game", "Filter", "Sort", "Actions",
                                      "Fictional 7", "Currently Playing"):
                            self.assertIn(label, text)
                        self.assertEqual(app.focused.id, "entries")
                        self.assertEqual(app.current().id, selected_id)
                        mark = app.query_one("#wordmark").region
                        rendered = [row[mark.x:mark.right].rstrip() for row in grid[mark.y:mark.bottom - 1]]
                        self.assertEqual(rendered, BANNER.splitlines() if width >= 140 and height >= 30
                                         else ["ame-backlog"])
                        actual = next(row for row in grid if "Fictional 0" in row)
                        self.assertEqual("…" in actual, width == 80)
                    await pilot.press("tab")
                    self.assertEqual(app.focused.id, "backlog")
                    self.assertTrue(app.focused.styles.text_style.underline)
                    await self.go(app, pilot, "installed")
                    self.assertEqual(app.query_one(".active-view", Button).label.plain, "[Installed]")
                    await self.go(app, pilot, "library")
                    await pilot.press("end", "enter")
                    self.assertIsInstance(app.screen, Details)
                    await self.go(app, pilot, "membership")
                    self.assertTrue(store.get(library_game.id).backlog)
                    await self.go(app, pilot, "backlog")
                    await pilot.press("end", "enter")
                    await self.go(app, pilot, "complete")
                    self.assertEqual(store.get(library_game.id).status, "Completed")
                    self.assertFalse(store.get(library_game.id).backlog)
                    await self.go(app, pilot, "add")
                    self.assertIsInstance(app.screen, Editor)
                    await self.go(app, pilot, "save")
                    self.assertIn("Could not save", str(app.screen.query_one("#error").content))
                    await pilot.press("escape")
                    self.assertNotIsInstance(app.screen, Editor)
                    await self.go(app, pilot, "add")
                    app.post_message(events.Paste("Fictional station"))
                    await pilot.pause()
                    await self.go(app, pilot, "save")
                    self.assertEqual(app.view, "Library")
                    self.assertEqual(app.current().title, "Fictional station")
                    await self.go(app, pilot, "sort")
                    await pilot.press("down", "enter")
                    self.assertEqual(app.filters.sort, "Rating")
                    await self.go(app, pilot, "filter")
                    await pilot.press("escape")
                    self.assertEqual(app.focused.id, "filter")
                    await self.go(app, pilot, "actions")
                    self.assertIsInstance(app.screen, Choices)
                    await pilot.press("down", "down", "enter")
                    self.assertIn("Purchase occurrences: 0", app.screen.message)
                    self.assertFalse(list(path.iterdir()))

    async def test_confirmation_and_restore(self):
        path = sandbox(self)
        store = Store(path / "fictional.sqlite3")
        self.addCleanup(store.close)
        game = store.save(Game("Fictional archive", backlog=1))
        backups = path / "snapshots"
        snapshot = store.backup(backups)
        malformed = path / "invalid.json"
        malformed.write_text("[]", encoding="utf-8")
        app = BacklogApp(store, None, backups)
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press("h")
            self.assertIsInstance(app.screen, Confirm)
            self.assertEqual(app.focused.id, "cancel")
            await pilot.press("enter")
            self.assertFalse(store.get(game.id).hidden)
            await pilot.press("h", "tab", "enter")
            self.assertTrue(store.get(game.id).hidden)
            await pilot.press("f")
            app.screen.query_one("#source").value = "Any"
            app.screen.query_one("Checkbox").value = True
            await pilot.press(*["tab"] * 7, "enter")
            self.assertTrue(app.filters.show_hidden)
            await pilot.press("d", "escape")
            self.assertEqual(len(store.list(Filters(show_hidden=True))), 1)
            await pilot.press("d", "tab", "enter")
            self.assertEqual(store.list(Filters(show_hidden=True)), [])

            async def review(source):
                await pilot.press("ctrl+r")
                self.assertIsInstance(app.screen, RestoreDialog)
                app.post_message(events.Paste(str(source)))
                await pilot.pause()
                await pilot.press("tab", "enter")
                self.assertIsInstance(app.screen, Confirm)
                self.assertEqual(app.focused.id, "cancel")

            await pilot.press("ctrl+r", "tab", "enter")
            self.assertIn("Enter a snapshot", str(app.screen.query_one("#error").content))
            await pilot.press("escape")
            await review(snapshot)
            await pilot.press("enter")
            self.assertEqual(store.list(), [])
            await review(malformed)
            await pilot.press("tab", "enter")
            self.assertIn("Restore failed", str(app.query_one("#message").content))
            self.assertFalse(list(backups.glob("recovery-*.json")))
            await review(snapshot)
            await pilot.press("tab", "enter")
            self.assertEqual(store.list(), [game])
            self.assertEqual(len(list(backups.glob("recovery-*.json"))), 1)
