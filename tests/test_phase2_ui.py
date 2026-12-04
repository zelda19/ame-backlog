"""Headless keyboard and paste tests against fictional, workspace-local data."""

import unittest

from textual import events
from textual.widgets import Input, Label, ListView, Select, Static, TextArea

from ame_backlog.cli import demo_store
from ame_backlog.store import Game, Store
from ame_backlog.ui import BacklogApp, Confirm, PurchaseEditor, PurchaseInput, PurchasePreview

from test_phase2 import sandbox


class PhaseTwoUI(unittest.IsolatedAsyncioTestCase):
    async def test_purchase_row_escape_keeps_or_discards_draft(self):
        path = sandbox(self)
        store = Store(path / "fictional.sqlite3")
        self.addCleanup(store.close)
        game = store.save(Game("Fictional Lantern"))
        backups = path / "backups"
        app = BacklogApp(store, None, backups)

        async with app.run_test(size=(80, 24)) as pilot:
            async def focus(widget_id):
                for _ in range(12):
                    if app.focused and app.focused.id == widget_id:
                        return
                    await pilot.press("tab")
                self.fail(f"Tab did not reach {widget_id}")

            await pilot.press("f6")
            app.post_message(events.Paste("Fictional Lantern - 5"))
            await pilot.pause()
            await pilot.press("tab", "enter")
            preview = app.screen
            self.assertIsInstance(preview, PurchasePreview)
            await pilot.press("enter", "escape")
            self.assertIs(app.screen, preview)
            self.assertEqual(preview.resolutions, {})

            edits = (
                ("amount", ("home", "shift+end", "x"), "x"),
                ("title", ("end", "x"), "Fictional Lanternx"),
                ("annotations", ("n",), "n"),
                ("gift", ("enter", "end", "enter"), "Gift received"),
                ("kind", ("enter", "end", "enter"), "DLC"),
                ("link", ("enter", "end", "enter"), game.id),
                ("parent", ("enter", "end", "enter"), game.id),
                ("keep", ("space",), True),
            )
            for field, keys, value in edits:
                with self.subTest(field=field):
                    await pilot.press("enter")
                    editor = app.screen
                    self.assertIsInstance(editor, PurchaseEditor)
                    await focus(field)
                    widget = app.focused
                    await pilot.press(*keys)
                    self.assertEqual(widget.value, value)
                    await pilot.press("escape")
                    self.assertIsInstance(app.screen, Confirm)
                    self.assertEqual(app.focused.id, "cancel")
                    await pilot.press("enter")
                    self.assertIs(app.screen, editor)
                    self.assertIs(app.focused, widget)
                    self.assertEqual(widget.value, value)
                    await pilot.press("escape", "tab", "enter")
                    self.assertIs(app.screen, preview)
                    self.assertEqual(preview.resolutions, {})
                    self.assertEqual(store.purchases(), [])

            await pilot.press("enter", "end", "x")
            await focus("apply")
            await pilot.press("enter")
            self.assertIs(app.screen, preview)
            saved = preview.resolutions[1]
            self.assertEqual(saved.title, "Fictional Lanternx")
            await pilot.press("enter", "end", "y", "escape")
            self.assertIsInstance(app.screen, Confirm)
            await pilot.press("tab", "enter")
            self.assertIs(app.screen, preview)
            self.assertEqual(preview.resolutions, {1: saved})
            await pilot.press("enter", "escape")
            self.assertIs(app.screen, preview)
            self.assertEqual(store.purchases(), [])
            self.assertFalse(backups.exists())

    async def test_keyboard_paste_cancel_commit_and_txt_reimport(self):
        path = sandbox(self)
        text = "Fictional Typo\nFictional Race - 5\nFictional Race - 5\nFictional Broken"
        txt = path / "fictional.txt"
        txt.write_bytes(("\ufeff" + text.upper().replace("\n", "\r\n")).encode("utf-8"))
        store = Store(path / "fictional.sqlite3")
        self.addCleanup(store.close)
        store.save(Game("Fictional Fixed"))
        second = store.save(Game("Fictional Fixed", source="Steam"))
        backups = path / "backups"
        app = BacklogApp(store, path / "prefs.json", backups)

        async with app.run_test(size=(100, 30)) as pilot:
            self.assertIn("Backlog", str(app.query_one("#summary", Static).content))
            await pilot.press("question_mark")
            self.assertIn("F6: import purchases", app.screen.message)
            await pilot.press("escape")
            await pilot.press("slash", "a", "f6", "b")
            search = app.query_one("#query", Input)
            self.assertTrue(search.has_focus)
            self.assertEqual(search.value, "ab")
            await pilot.press("escape")

            async def paste_preview():
                await pilot.press("f6")
                self.assertIsInstance(app.screen, PurchaseInput)
                self.assertTrue(app.screen.query_one(TextArea).has_focus)
                # Headless Textual has no terminal clipboard; dispatch the decoded
                # paste event through the app so it must route to the focused editor.
                app.post_message(events.Paste(text))
                await pilot.pause()
                await pilot.press("tab", "enter")
                self.assertIsInstance(app.screen, PurchasePreview)

            await paste_preview()
            await pilot.press("escape")
            self.assertEqual(store.purchases(), [])
            self.assertFalse(backups.exists())

            await paste_preview()
            await pilot.press("tab", "enter")
            self.assertIn("Row 1", str(app.screen.query_one("#error", Static).content))
            self.assertFalse(backups.exists())
            await pilot.press("shift+tab", "enter")
            self.assertIsInstance(app.screen, PurchaseEditor)
            self.assertTrue(app.screen.query_one("#title", Input).has_focus)
            await pilot.press("home", "shift+end", *"Fictional Fixed")
            self.assertIn("Ambiguous", str(app.screen.query_one("#matches", Static).content))
            await pilot.press("tab", *"garbage", *["tab"] * 7, "enter")
            self.assertIn("nonnegative", str(app.screen.query_one("#error", Static).content))
            await pilot.press(*["shift+tab"] * 7, "home", "shift+end", "0",
                              *["tab"] * 4, "enter", "end", "enter")
            self.assertEqual(app.screen.query_one("#link", Select).value, second.id)
            await pilot.press("tab", "tab", "tab", "enter")
            self.assertIsInstance(app.screen, PurchasePreview)
            await pilot.press("j", "j", "j", "k", "down", "enter")
            self.assertIsInstance(app.screen, PurchaseEditor)
            await pilot.press(*["tab"] * 9, "enter", "tab", "enter")
            self.assertIsInstance(app.screen, Confirm)
            self.assertEqual(store.purchases(), [])
            await pilot.press("tab", "enter")
            self.assertEqual(len(store.purchases()), 3)
            self.assertEqual(store.purchases()[0].game_id, second.id)
            self.assertEqual(store.purchase_totals(), (1000, 1000, 0, 0))
            self.assertEqual(len(list(backups.glob("backup-*.json"))), 1)

            await pilot.press("f6", "tab", "tab")
            self.assertTrue(app.screen.query_one("#purchase-path", Input).has_focus)
            await pilot.press(*str(txt), "tab", "enter")
            self.assertIsInstance(app.screen, PurchasePreview)
            rows = list(app.screen.query_one(ListView).query(Label))
            self.assertEqual(sum("already imported" in str(label.content) for label in rows), 3)
            await pilot.press("down", "down", "down", "enter")
            self.assertIsInstance(app.screen, PurchaseEditor)
            await pilot.press(*["tab"] * 9, "enter", "tab", "enter")
            self.assertIn("No new", str(app.query_one("#message", Static).content))
            self.assertEqual(len(store.purchases()), 3)
            self.assertEqual(len(list(backups.glob("backup-*.json"))), 1)
            await pilot.press("ctrl+t")
            self.assertIn("PHP 10.00", app.screen.message)

    async def test_demo_import_is_in_memory_and_disables_txt(self):
        path = sandbox(self)
        store = demo_store()
        self.addCleanup(store.close)
        self.assertEqual(store.purchase_totals(), (3350, 2500, 850, 0))
        app = BacklogApp(store, None, None)
        async with app.run_test(size=(100, 24)) as pilot:
            await pilot.press("f6")
            self.assertIsInstance(app.screen, PurchaseInput)
            self.assertFalse(list(app.screen.query("#purchase-path")))
            app.post_message(events.Paste("Fictional Demo - 10"))
            await pilot.pause()
            await pilot.press("tab", "enter", "tab", "enter")
            await pilot.press("tab", "enter")
            self.assertEqual(store.purchase_totals(), (4350, 3500, 850, 0))
            self.assertEqual(store.db.execute("PRAGMA database_list").fetchone()[2], "")
        self.assertEqual(list(path.iterdir()), [])
