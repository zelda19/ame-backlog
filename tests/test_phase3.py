"""Phase 3 fixtures: no sockets, real Steam roots, or external databases."""

import json
import os
import sqlite3
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from textual import events
from textual.widgets import Checkbox, Input, Static, TextArea

from ame_backlog.cli import demo_store
from ame_backlog.detection import additional_roots, scan_installs
from ame_backlog.steam import ENDPOINT, NoRedirect, SyncError, fetch_owned
from ame_backlog.store import STEAM_COLUMNS, Filters, Game, Store
from ame_backlog.ui import BacklogApp, ScanDialog, SecretInput, SteamDialog, SteamResult

from test_phase2 import resolution, sandbox

IDENTITY = "76561197960265729"
OTHER = "76561197960265730"
KEY = "a1" * 16  # Fictional.


def game(appid, **extra):
    return {"appid": appid, "name": "Fictional Game", **extra}


def response(*games, **extra):
    return json.dumps({"response": {"game_count": len(games), "games": games, **extra}}).encode()


def manifest(root, appid, folder="Fictional Game", flags="4", *, create=True):
    steamapps = root / "steamapps"
    steamapps.mkdir(parents=True, exist_ok=True)
    path = steamapps / f"appmanifest_{appid}.acf"
    path.write_text(f'"AppState"\n{{\n"appid" "{appid}"\n"installdir" "{folder}"\n'
                    f'"StateFlags" "{flags}"\n}}\n', encoding="utf-8")
    if create:
        (steamapps / "common" / folder).mkdir(parents=True, exist_ok=True)
    return path


class PhaseThree(unittest.TestCase):
    def setUp(self):
        self.path = sandbox(self)
        self.store = Store(self.path / "fictional.sqlite3")
        self.addCleanup(self.store.close)
        self.backups = self.path / "backup"

    def sync(self, *rows, **extra):
        games = fetch_owned(IDENTITY, 1, KEY, lambda _: (200, response(*rows, **extra)))
        return self.store.reconcile_steam(IDENTITY, games, self.backups)

    def test_https_request_scope_and_sanitized_failures(self):
        def fake(request):
            url = urlsplit(request.full_url)
            self.assertEqual(request.full_url.split("?")[0], ENDPOINT)
            self.assertNotIn(KEY, request.full_url)
            self.assertEqual(request.get_header("X-webapi-key"), KEY)
            self.assertNotIn("X-webapi-key", request.headers)
            self.assertEqual(json.loads(parse_qs(url.query)["input_json"][0]), {
                "steamid": IDENTITY, "include_appinfo": True, "include_played_free_games": True,
            })
            self.assertIsNone(NoRedirect().redirect_request(request, None, 302, "", {}, ENDPOINT))
            return 200, response(game(1, playtime_forever=0))
        self.assertEqual(fetch_owned(IDENTITY, 1, KEY, fake)[0].minutes, 0)
        for status in (302, 403, 429, 503):
            mock = Mock(return_value=(status, KEY.encode()))
            with self.subTest(status=status), self.assertRaises(SyncError) as error:
                fetch_owned(IDENTITY, 1, KEY, mock)
            self.assertNotIn(KEY, str(error.exception))
            mock.assert_called_once()
        for failure in (OSError(KEY), HTTPError(ENDPOINT, 403, KEY, {}, None)):
            with self.assertRaises(SyncError) as error:
                fetch_owned(IDENTITY, 1, KEY, Mock(side_effect=failure))
            self.assertNotIn(KEY, str(error.exception))

    def test_sync_reconciliation_preserves_manual_and_deleted_state(self):
        linked = self.store.save(Game("Custom title", source="Steam", appid=1, rating=9,
                                      backlog=1, hidden=1, hours=2, path="/fictional/manual", notes="Keep"))
        unrelated = self.store.save(Game("Fictional Game"))
        deleted = self.store.save(Game("Deleted", source="Steam", appid=4))
        self.store.delete(deleted.id)
        self.assertEqual(self.sync(game(1, playtime_forever=200), game(2), game(4)), 2)
        first = self.store.get(linked.id)
        self.assertEqual(first, replace(linked, steam_minutes=200, presence="Returned"))
        self.assertEqual(self.store.get(unrelated.id), unrelated)
        self.sync(game(1, playtime_forever=100), game(3), game(4))
        self.sync(game(1), game(3), game(4))
        self.assertEqual(self.store.get(linked.id).steam_minutes, 100)
        rows = {g.appid: g for g in self.store.list(Filters(show_hidden=True))}
        self.assertEqual(rows[2].presence, "Not returned")
        self.assertEqual((rows[3].backlog, rows[3].steam_minutes), (0, None))
        self.assertNotIn(4, rows)
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.save(Game("Duplicate", source="Steam", appid=1))
        self.assertEqual(len(list(self.backups.glob("backup-*.json"))), 3)

    def test_inconclusive_failed_and_mismatched_leave_state_unchanged(self):
        self.sync(game(1), game(2))
        before = self.store.list(), self.store.steam_sync(), sorted(self.backups.iterdir())
        for body in (
            b"not JSON", b"{}", response(), response(game(1), game_count=2),
            response(game(1), game(1)), response(game(0)), response(game(True)),
            response(game(1, playtime_forever=False)), response(game(2)),
            response(game(1), steamid=OTHER), response(game(1, name=KEY)),
            b'{"response":{"game_count":2,"game_count":1,"games":[]}}',
        ):
            with self.subTest(body=body), self.assertRaises(SyncError):
                fetch_owned(IDENTITY, 1, KEY, lambda _: (200, body))
        with self.assertRaisesRegex(SyncError, "partial"):
            self.sync(game(1))
        with self.assertRaisesRegex(SyncError, "bound"):
            self.store.reconcile_steam(OTHER, fetch_owned(
                OTHER, 1, KEY, lambda _: (200, response(game(1), game(2)))), self.backups)
        self.assertEqual((self.store.list(), self.store.steam_sync(), sorted(self.backups.iterdir())), before)

    def test_atomic_backup_failure_and_snapshot_round_trip(self):
        linked = self.store.save(Game("Fictional Round Trip", source="Steam", appid=1))
        text = "Fictional Round Trip - 5"
        self.store.import_purchases(text, {1: resolution(text, game_id=linked.id)}, self.backups)
        games = fetch_owned(IDENTITY, 1, KEY, lambda _: (200, response(game(1, playtime_forever=7), game(2))))
        obstruction = self.path / "file"
        obstruction.write_text("Fictional", encoding="utf-8")
        with self.assertRaises(OSError):
            self.store.reconcile_steam(IDENTITY, games, obstruction)
        self.store.db.execute("""
            CREATE TEMP TRIGGER reject_steam BEFORE INSERT ON games
            WHEN NEW.appid = 2 BEGIN SELECT RAISE(ABORT, 'fictional'); END
        """)
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.reconcile_steam(IDENTITY, games, self.backups)
        self.assertEqual((self.store.get(linked.id), self.store.steam_sync()), (linked, None))
        self.sync(game(1, playtime_forever=7))
        self.store.record_detection({1: str(self.path / "Game")}, self.backups)
        synced = self.store.get(linked.id), self.store.steam_sync()
        current = self.store.backup(self.backups)
        data = json.loads(current.read_bytes())
        self.assertNotIn(KEY, current.read_text())
        legacy = self.path / "v2.json"
        data.pop("steam_sync")
        data["version"] = 2
        for row in data["games"]:
            for column in STEAM_COLUMNS:
                row.pop(column)
        legacy.write_text(json.dumps(data))
        recovery = self.store.restore(legacy, self.backups)
        self.assertEqual((self.store.get(linked.id), self.store.steam_sync()), (linked, None))
        self.store.restore(recovery, self.backups)
        self.assertEqual((self.store.get(linked.id), self.store.steam_sync()), synced)
        self.assertEqual(self.store.purchases()[0].game_id, linked.id)

    def test_native_flatpak_legacy_and_external_evidence(self):
        home = self.path / "home"
        native = home / ".local/share/Steam"
        flatpak = home / ".var/app/com.valvesoftware.Steam/.local/share/Steam"
        external = self.path / 'Fictional "Disk"'
        manifest(native, 1, "Papel 月")
        manifest(flatpak, 2)
        manifest(external, 3)
        (native / "steamapps/libraryfolders.vdf").write_bytes(
            ('\ufeff// Fictional index\r\n"libraryfolders"\r\n{\r\n"0"\r\n{\r\n'
             f'"path" "{native}"\r\n"apps"\r\n{{\r\n"1" "10"\r\n}}\r\n}}\r\n'
             f'"1" "{str(external).replace(chr(34), chr(92) + chr(34))}"\r\n}}\r\n').encode())
        evidence = scan_installs(home, (), (1, 2, 3))
        self.assertEqual((set(evidence.paths), evidence.accessible, evidence.invalid, evidence.unapproved),
                         ({1, 2}, 2, 0, (external,)))
        evidence = scan_installs(home, additional_roots(str(external)), (1, 2, 3))
        self.assertEqual((set(evidence.paths), evidence.accessible, evidence.unapproved), ({1, 2, 3}, 3, ()))

    def test_invalid_manifests_disconnected_roots_and_override(self):
        root, offline = self.path / "Library", self.path / "Missing Drive"
        good = manifest(root, 1)
        manifest(root, 2, "../escape", create=False)
        manifest(root, 3, flags="6")
        manifest(root, 4, create=False, folder="Missing")
        (good.parent / "appmanifest_5.acf").symlink_to(good)
        os.mkfifo(good.parent / "appmanifest_6.acf")
        for index, content in enumerate((
            b'\xff', b'"AppState" {', b'"AppState"\n{\n"appid" "9"\n"APPID" "10"\n}',
            b'"AppState"\n{\n}\n"junk"', b'"AppState" [$LINUX]\n{\n}',
        ), 7):
            (good.parent / f"appmanifest_{index}.acf").write_bytes(content)
        evidence = scan_installs(self.path, (root, offline), tuple(range(1, 12)))
        self.assertEqual(set(evidence.paths), {1})
        self.assertEqual((evidence.accessible, evidence.unavailable, evidence.invalid), (1, 5, 8))
        a = self.store.save(Game("Fictional", source="Steam", appid=1, install="Missing",
                                 path="/fictional/manual"))
        self.store.record_detection(evidence.paths, self.backups)
        self.assertEqual(self.store.get(a.id).effective_install, "Missing")
        self.store.save(replace(self.store.get(a.id), install="Unknown"))
        self.assertEqual(self.store.get(a.id).effective_install, "Installed")
        self.store.record_detection(scan_installs(self.path, (offline,), (1,)).paths, self.backups)
        self.assertEqual(self.store.get(a.id).effective_install, "Unknown")
        self.assertEqual(self.store.get(a.id).path, a.path)
        for bad in ("relative", "/valid/../escape", "/", "//invalid", "/root\0evil"):
            with self.assertRaises(ValueError):
                additional_roots(bad)


class PhaseThreeUI(unittest.IsolatedAsyncioTestCase):
    async def test_keyboard_sync_scan_result_and_cancel(self):
        path = sandbox(self)
        store = Store(path / "fictional.sqlite3")
        self.addCleanup(store.close)
        library = path / "Library"
        manifest(library, 1)
        transport = Mock(return_value=(200, response(game(1, playtime_forever=30))))
        app = BacklogApp(store, None, path / "backups", steam_transport=transport, scan_home=path)
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press("f7", "escape")
            transport.assert_not_called()
            await pilot.press("f7")
            self.assertIsInstance(app.screen, SteamDialog)
            self.assertTrue(app.screen.query_one("#steam-id", Input).has_focus)
            app.screen.query_one("#steam-id", Input).value = IDENTITY
            await pilot.press("tab", "1", "tab")
            secret = app.screen.query_one(SecretInput)
            app.post_message(events.Paste(KEY))
            await pilot.pause()
            self.assertTrue(secret.password and secret.value == KEY)
            with patch.object(app, "copy_to_clipboard") as clipboard:
                await pilot.press("home", "shift+end", "ctrl+c")
                clipboard.assert_not_called()
            await pilot.press("tab", "tab", "enter")
            self.assertIn("Confirm", str(app.screen.query_one("#error", Static).content))
            transport.assert_not_called()
            await pilot.press("shift+tab", "space", "tab", "enter")
            await pilot.pause()
            self.assertIsInstance(app.screen, SteamResult)
            self.assertIn("succeeded", app.screen.message)
            self.assertFalse(secret.value)
            await pilot.press("escape", "l", "enter")
            self.assertIn("Steam minutes: 30", str(app.query_one("#message", Static).content))
            await pilot.press("f8")
            self.assertIsInstance(app.screen, ScanDialog)
            self.assertTrue(app.screen.query_one(TextArea).has_focus)
            app.post_message(events.Paste(str(library)))
            await pilot.pause()
            await pilot.press("tab", "enter")
            await pilot.pause()
            self.assertIsInstance(app.screen, SteamResult)
            self.assertIn("evidence for 1 of 1", app.screen.message)
            await pilot.press("enter")
            self.assertNotIsInstance(app.screen, SteamResult)
            self.assertEqual(store.list()[0].effective_install, "Installed")
            await pilot.press("f7")
            self.assertEqual(app.screen.query_one("#steam-id", Input).value, IDENTITY)
            app.screen.query_one("#steam-id", Input).value = OTHER
            app.screen.query_one("#known-app", Input).value = "1"
            app.screen.query_one(SecretInput).value = KEY
            app.screen.query_one(Checkbox).value = True
            await pilot.press("tab", "tab", "tab", "tab", "enter")
            self.assertIn("bound account", app.screen.message)
            transport.assert_called_once()

    async def test_demo_blocks_both_actions(self):
        path = sandbox(self)
        store = demo_store()
        self.addCleanup(store.close)
        transport = Mock()
        app = BacklogApp(store, None, None, steam_transport=transport)
        with patch("ame_backlog.ui.scan_installs") as scans:
            async with app.run_test(size=(80, 24)) as pilot:
                for key in ("f7", "f8"):
                    await pilot.press(key)
                    self.assertIn("disabled", str(app.query_one("#message", Static).content))
            scans.assert_not_called()
        transport.assert_not_called()
        self.assertEqual(list(path.iterdir()), [])
