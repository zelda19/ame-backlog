"""Offline tests; only the explicit workspace sandbox may receive writes."""

import os
import unittest
from dataclasses import replace
from pathlib import Path

from ame_backlog.cli import demo_store, load_filters, save_filters, xdg
from ame_backlog.store import Filters, Game, Store


class PhaseOne(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[1]
        base = Path(os.environ["AME_PHASE1_TEST_ROOT"]).resolve()
        self.assertEqual(base.parent, root)
        self.assertTrue(base.name.startswith(".phase1-check-"))
        for name in ("HOME", "XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME",
                     "XDG_STATE_HOME", "TMPDIR"):
            self.assertTrue(Path(os.environ[name]).resolve().is_relative_to(base))
        self.path = base / self._testMethodName
        self.path.mkdir(exist_ok=False)
        self.store = Store(self.path / "library.sqlite3")
        self.addCleanup(self.store.close)

    def test_crud_transitions_and_persistence(self):
        g = self.store.save(Game("Fictional Meteors", source="Steam", appid=922337, notes="Initial"))
        self.assertEqual(self.store.list(backlog=True), [])
        g = self.store.set_backlog(g, True)
        self.assertEqual(self.store.list(backlog=True), [g])
        g = self.store.save(replace(g, status="Currently Playing", notes="One\nTwo", rating=10))
        g = self.store.set_backlog(g, False)
        self.assertEqual(g.status, "Currently Playing")
        g = self.store.save(replace(g, status="Completed", backlog=1))
        self.assertEqual(g.backlog, 0)
        self.assertIsNotNone(g.completed)
        requeued = self.store.set_backlog(g, True)
        self.assertEqual((requeued.status, requeued.completed, requeued.backlog),
                         ("Not Started", g.completed, 1))
        dropped = self.store.save(replace(requeued, status="Dropped"))
        self.assertEqual((dropped.backlog, dropped.completed), (0, g.completed))
        reopened = Store(self.path / "library.sqlite3")
        try:
            self.assertEqual(reopened.get(g.id), dropped)
        finally:
            reopened.close()
        self.store.delete(g.id)
        self.assertEqual(self.store.list(), [])
        self.assertEqual(self.store.db.execute("SELECT appid FROM deleted_appids").fetchall(),
                         [(922337,)])

    def test_search_filters_picker_and_config(self):
        active = self.store.save(Game("Fictional Satellite", notes="OCEAN\nStorm", source="Recomp",
                                      backlog=1, install="Installed", hours=2))
        self.store.save(Game("Fictional Kite", kind="DLC", backlog=1, status="On Hold"))
        self.store.save(Game("Fictional Sunset", backlog=1, hidden=1, rating=10))
        self.store.save(Game("Fictional Star", backlog=1, install="Missing"))
        f = Filters(query="ocean", source="Recomp", status="Not Started", membership="Yes",
                    install="Installed", kind="Game", sort="Playtime")
        self.assertEqual(self.store.list(f), [active])
        self.assertEqual(len(self.store.list()), 3)
        self.assertEqual(len(self.store.list(Filters(show_hidden=True))), 4)
        self.assertEqual(self.store.pick(), active)
        self.assertEqual(self.store.pick(installed_only=True), active)
        self.assertEqual(self.store.list(Filters(sort="Playtime"))[0], active)
        config = xdg("XDG_CONFIG_HOME", ".config") / "store-test-filters.json"
        self.assertEqual(config.parent.parent, Path(os.environ["XDG_CONFIG_HOME"]))
        save_filters(config, f)
        self.assertEqual(load_filters(config), f)

    def test_snapshot_restore_and_recovery(self):
        a = self.store.save(Game("Fictional First", rating=3))
        backup = self.store.backup(self.path)
        b = self.store.save(Game("Fictional Second", notes="Recovery"))
        invalid = self.path / "invalid.json"
        invalid.write_text('{"version":1,"games":[{}],"deleted_appids":[]}', encoding="utf-8")
        with self.assertRaises(ValueError):
            self.store.restore(invalid, self.path)
        self.assertEqual(self.store.list(), [a, b])
        self.assertEqual(list(self.path.glob("recovery-*.json")), [])
        recovery = self.store.restore(backup, self.path)
        self.assertEqual(self.store.list(), [a])
        self.store.restore(recovery, self.path)
        self.assertEqual(self.store.list(), [a, b])

    def test_demo_store_has_no_disk_database(self):
        demo = demo_store()
        try:
            self.assertEqual(demo.db.execute("PRAGMA database_list").fetchone()[2], "")
            self.assertEqual(len(demo.list(backlog=True)), 2)
            self.assertEqual(len(demo.list()), 3)
            demo.delete(demo.list()[0].id)
        finally:
            demo.close()
        fresh = demo_store()
        try:
            self.assertEqual(len(fresh.list()), 3)
        finally:
            fresh.close()
