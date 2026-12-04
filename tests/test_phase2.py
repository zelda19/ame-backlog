"""Fictional purchase tests. All files stay in a fresh workspace sandbox."""

import json
import os
import sqlite3
import unittest
from dataclasses import replace
from pathlib import Path

from ame_backlog.purchases import Resolution, amount, parse_list
from ame_backlog.store import STEAM_COLUMNS, Filters, Game, Store, read_snapshot


def sandbox(test):
    base = Path(os.environ["AME_PHASE1_TEST_ROOT"]).resolve()
    test.assertEqual(base.parent, Path(__file__).resolve().parents[1])
    test.assertTrue(base.name.startswith(".phase1-check-"))
    for name in ("HOME", "XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME",
                 "XDG_STATE_HOME", "XDG_RUNTIME_DIR", "TMPDIR"):
        test.assertTrue(Path(os.environ[name]).resolve().is_relative_to(base))
    path = base / test._testMethodName
    path.mkdir()
    return path


def resolution(text, index=1, **changes):
    return replace(Resolution.from_line(parse_list(text)[1][index - 1]), **changes)


class PhaseTwo(unittest.TestCase):
    def setUp(self):
        self.path = sandbox(self)
        self.database = self.path / "fictional.sqlite3"
        self.store = Store(self.database)
        self.addCleanup(self.store.close)
        self.backups = self.path / "backups"

    def test_rightmost_price_case_annotations_and_invalid(self):
        _, rows = parse_list(
            "\ufeff Fictional Station - 2 - pHp 1,234.5 [gIfT sEnT; DlC]\r\n"
            "Fictional Zero - ₱0\nFictional Suffix - 10 PHP (limited)\n"
            "Missing or negative - -12\nBroken - PHP 12.345\nConflicting - 1 gift sent; gift received"
        )
        self.assertEqual((rows[0].title, rows[0].cents, rows[0].annotations, rows[0].gift, rows[0].kind),
                         ("Fictional Station - 2", 123450, "[gIfT sEnT; DlC]", "Gift sent", "DLC"))
        self.assertEqual([r.cents for r in rows[1:3]], [0, 1000])
        self.assertTrue(all(r.error for r in rows[3:]))
        self.assertEqual((amount(""), amount("0"), amount("3.2")), (None, 0, 320))
        for invalid in ("-1", "10.999", "1,00", "1e4", "999999999999999999999999"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                amount(invalid)
        with self.assertRaises(ValueError):
            parse_list(" \n")
        with self.assertRaisesRegex(ValueError, "Row 1"):
            self.store.import_purchases("not a purchase", {}, self.backups)
        self.assertFalse(self.backups.exists())

    def test_thirty_fictional_rows_and_persistence(self):
        text = "\n".join([f"Fictional Marble Quest {i:02} - 240" for i in range(1, 29)]
                         + ["Fictional Amber Moon - 220.81", "Fictional Firefly - 293.96 [gift sent]"])
        sent = resolution(text, 30)
        with self.assertRaisesRegex(ValueError, "owned"):
            self.store.import_purchases(text, {30: replace(sent, create=True)}, self.backups)
        self.assertEqual(self.store.import_purchases(text, {30: sent}, self.backups), 30)
        [before] = self.backups.glob("backup-*.json")
        self.assertEqual(read_snapshot(before), ([], [], []))
        reopened = Store(self.database)
        self.addCleanup(reopened.close)
        self.assertEqual(reopened.purchase_totals(), (723477, 694081, 29396, 0))
        self.assertEqual(len(reopened.purchases()), 30)
        last = reopened.purchases()[-1]
        self.assertEqual((last.occurrence, last.game_id, last.gift), (30, None, "Gift sent"))
        self.assertEqual(reopened.list(), [])

    def test_occurrences_exact_reimport_partial_and_overlap(self):
        text = "Fictional Race - 5\nFictional Race - 5"
        self.assertEqual(self.store.import_purchases(
            text, {2: resolution(text, 2, skip=True)}, self.backups), 1)
        self.assertEqual(self.store.import_purchases(text, {}, self.backups), 1)
        variant = "\ufeff  FICTIONAL   RACE - 5\r\n\r\nfictional race - 5\r\n"
        self.assertEqual(self.store.import_purchases(variant, {}, self.backups), 0)
        distinct = "Fictional Race - PHP 5.00 (another order)\nFictional Kite - 1"
        with self.assertRaisesRegex(ValueError, "possible overlap"):
            self.store.import_purchases(distinct, {}, self.backups)
        self.assertEqual(self.store.import_purchases(
            distinct, {1: resolution(distinct, keep_overlap=True)}, self.backups), 2)
        self.assertEqual([r.occurrence for r in self.store.purchases()], [1, 2, 1, 2])
        self.assertEqual(len(list(self.backups.glob("backup-*.json"))), 3)

    def test_corrections_explicit_link_dlc_gift_and_price(self):
        first = self.store.save(Game("Fictional Base", source="Steam"))
        second = self.store.save(Game(first.title, source="Other"))
        self.store.save(Game("Fictional Unknown"))
        text = ("Fictional Typo\nFictional Lantern - 4 [DLC]\nFictional Map - 9 [gift received]"
                "\nFictional Missing Price")
        rows = {
            1: resolution(text, title=second.title, cents=0, game_id=second.id),
            2: resolution(text, 2, create=True, parent_id=first.id),
            3: resolution(text, 3, create=True),
            4: resolution(text, 4),
        }
        self.assertEqual(self.store.import_purchases(text, rows, self.backups), 4)
        zero, dlc, gift, unknown = self.store.purchases()
        self.assertEqual((zero.raw, zero.title, zero.cents, zero.game_id),
                         ("Fictional Typo", second.title, 0, second.id))
        self.assertEqual((self.store.get(dlc.game_id).kind, dlc.parent_id), ("DLC", first.id))
        self.assertIsNotNone(gift.game_id)
        self.assertIsNone(unknown.cents)
        self.assertEqual(self.store.purchase_totals(), (400, 400, 0, 1))
        self.assertEqual([g.id for g in self.store.list(Filters(sort="Price"))][:2],
                         [dlc.game_id, second.id])
        corrected = "Fictional Base - PHP 0"
        with self.assertRaisesRegex(ValueError, "possible overlap"):
            self.store.import_purchases(corrected, {}, self.backups)
        with self.assertRaises(ValueError):
            self.store.save(replace(first, kind="DLC"))
        self.store.delete(first.id)
        self.store.delete(second.id)
        self.assertIsNone(self.store.purchases()[1].parent_id)
        self.assertIsNone(self.store.purchases()[0].game_id)
        self.assertEqual(self.store.purchase_totals(), (400, 400, 0, 1))

    def test_backup_failure_and_atomic_rollback_after_insert(self):
        text = "Fictional Created - 1\nFictional Fail - 2"
        resolutions = {1: resolution(text, create=True)}
        blocked = self.path / "not-a-directory"
        blocked.write_text("fictional", encoding="utf-8")
        with self.assertRaises(OSError):
            self.store.import_purchases(text, resolutions, blocked)
        with self.assertRaisesRegex(ValueError, "requires a pre-import backup"):
            self.store.import_purchases(text, resolutions, None)
        self.store.db.execute("""
            CREATE TRIGGER fictional_failure BEFORE INSERT ON purchases
            WHEN NEW.occurrence = 2 BEGIN SELECT RAISE(ABORT, 'fictional write failure'); END
        """)
        with self.assertRaisesRegex(sqlite3.IntegrityError, "fictional write failure"):
            self.store.import_purchases(text, resolutions, self.backups)
        self.assertEqual(self.store.list(), [])
        self.assertEqual(self.store.purchases(), [])
        [before] = self.backups.glob("backup-*.json")
        self.assertEqual(read_snapshot(before), ([], [], []))

    def test_v1_migration_v2_restore_and_bad_links(self):
        old = self.path / "fictional-v1.sqlite3"
        with sqlite3.connect(old) as db:
            for (sql,) in self.store.db.execute(
                "SELECT sql FROM sqlite_master WHERE name IN ('games', 'deleted_appids')"
            ):
                db.execute(sql.split(", steam_minutes")[0] + ")" if ", steam_minutes" in sql else sql)
            db.execute("INSERT INTO deleted_appids VALUES (987654)")
            db.execute("PRAGMA user_version = 1")
        db.close()
        migrated = Store(old)
        self.addCleanup(migrated.close)
        self.assertEqual(migrated.db.execute("PRAGMA user_version").fetchone(), (3,))
        game = migrated.save(Game("Fictional Recovery"))
        text = "Fictional Recovery - 9"
        migrated.import_purchases(text, {1: resolution(text, game_id=game.id)}, self.backups)
        current = migrated.backup(self.backups)
        payload = json.loads(current.read_text(encoding="utf-8"))
        self.assertEqual(payload["deleted_appids"], [987654])
        legacy = self.path / "version1.json"
        legacy_games = [{k: v for k, v in g.items() if k not in STEAM_COLUMNS}
                        for g in payload["games"]]
        legacy.write_text(json.dumps({"version": 1, "games": legacy_games,
                                      "deleted_appids": payload["deleted_appids"]}), encoding="utf-8")
        recovery = migrated.restore(legacy, self.backups)
        self.assertEqual(migrated.list(), [game])
        self.assertEqual(migrated.purchases(), [])
        migrated.restore(recovery, self.backups)
        self.assertEqual(migrated.import_purchases(text, {}, self.backups), 0)
        self.assertEqual((migrated.purchases()[0].game_id, migrated.purchase_totals()[0]), (game.id, 900))
        recovery_count = len(list(self.backups.glob("recovery-*.json")))
        payload["purchases"][0]["game_id"] = 91827
        payload.pop("steam_sync")
        payload.pop("steam_observation")
        payload.update(version=2, games=legacy_games)
        invalid = self.path / "invalid-v2.json"
        invalid.write_text(json.dumps(payload), encoding="utf-8")
        with self.assertRaises(ValueError):
            migrated.restore(invalid, self.backups)
        self.assertEqual(migrated.purchase_totals()[0], 900)
        self.assertEqual(len(list(self.backups.glob("recovery-*.json"))), recovery_count)
