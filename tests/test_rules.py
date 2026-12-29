import gzip
from pathlib import Path
import struct
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

import rules
from rulebook import CATALOG, RULES
from store import LOCK


class RuleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.rules = rules.WorldRules(self.root)
        self.values = {'pvp': True, 'random_tick_speed': 3}
        self.rules.update({k: self.values for k in rules.WORLDS})
        self.game = Mock(closing=False)
        self.game.status.return_value = 'online'
        self.change = dict(pvp=dict(before=True, after=False))

    def test_paper_catalog(self):
        self.assertEqual(len(RULES), 58)
        self.assertEqual(len(CATALOG), len(RULES))
        for name, rule in RULES.items():
            with self.subTest(name=name):
                self.assertRegex(name, r'^[a-z_]+$')
                self.assertTrue(rule.accepts(rule.default))
                self.assertFalse(rule.accepts(str(rule.default)))
                if type(rule.default) is int:
                    self.assertFalse(rule.accepts(True))
                    self.assertFalse(rule.accepts(rule.max + 1))
                    self.assertFalse(rule.accepts(rule.min - 1))
                else:
                    self.assertFalse(rule.accepts(1))

    def test_cold_read_signed_int_boolean_and_corrupt_world(self):
        path = self.root/'dimensions/minecraft/overworld/data/minecraft/game_rules.dat'
        path.parent.mkdir(parents=True)
        raw = b'\x0a\0\0\x0a\0\x04data\x01\0\rminecraft:pvp\x01'
        key = b'minecraft:fire_spread_radius_around_player'
        raw += b'\x03' + struct.pack('>H', len(key)) + key + struct.pack('>i', -1) + b'\0\0'
        path.write_bytes(gzip.compress(raw))
        self.rules.reload()
        self.assertEqual(self.rules.worlds, {'overworld': dict(pvp=True, fire_spread_radius_around_player=-1)})
        for bad in (b'junk', gzip.compress(raw[:-3]), gzip.compress(b'no rules')):
            path.write_bytes(bad)
            self.rules.reload()
            self.assertFalse(self.rules.worlds)

    def test_bad_or_stale_batch_sends_nothing(self):
        for other in (dict(random_tick_speed=dict(before=3, after=99999)),
                      dict(random_tick_speed=dict(before=1, after=2)),
                      dict(random_tick_speed=dict(before=3, after=True)),
                      {'pvp false\nstop': dict(before=True, after=False)}):
            with self.assertRaises(ValueError):
                self.rules.apply(self.game, 'overworld', self.change | other)
        with self.assertRaises(ValueError):
            self.rules.apply(self.game, 'overworld run stop', self.change)
        self.game.status.return_value = 'sleep'
        with self.assertRaises(ValueError):
            self.rules.apply(self.game, 'overworld', self.change)
        self.game.send.assert_not_called()

    def test_revision_and_confirmation_from_heartbeat(self):
        revision = self.rules.revision
        self.rules.update(self.rules.worlds)
        self.assertEqual(self.rules.revision, revision)
        sent = threading.Event()
        self.game.send.side_effect = lambda _: sent.set()

        def heartbeat():
            if sent.wait(1):
                self.rules.update(self.rules.worlds | {'the_end': self.values | {'pvp': False}})

        worker = threading.Thread(target=heartbeat)
        worker.start()
        with LOCK:
            self.rules.apply(self.game, 'the_end', self.change)
        worker.join()
        self.game.send.assert_called_once_with('minecraft:execute in minecraft:the_end run minecraft:gamerule minecraft:pvp false')
        self.assertNotEqual(self.rules.revision, revision)
        self.assertTrue(self.rules.worlds['overworld']['pvp'])
        self.assertFalse(self.rules.worlds['the_end']['pvp'])
        self.assertFalse(self.rules.busy)

    def test_no_confirmation_is_not_success(self):
        with patch.object(self.rules.changed, 'wait_for', return_value=False):
            with self.assertRaisesRegex(ValueError, 'не подтвердил'):
                self.rules.apply(self.game, 'overworld', self.change)
        self.assertTrue(self.rules.worlds['overworld']['pvp'])
        self.assertFalse(self.rules.busy)
