"""One-shot jobs run on the server clock, across refreshes and player reconnects."""
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch, Mock

import game
from maintenance import Plan


class MaintenanceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        for key, path in [('ROOT', root), ('GAME', root/'game'), ('BACKUPS', root/'backups')]:
            self.enterContext(patch.object(game, key, path))
        self.game = game.Game()
        self.game.proc = Mock()
        self.game.heartbeat = time.monotonic()
        self.game.snapshot = {'players': [{'name': 'Alice'}]}
        self.game.send = Mock()
        self.worker = self.enterContext(patch.object(game.threading, 'Thread'))

    def test_idle_waits_for_disconnect_and_fresh_ten_seconds(self):
        g = self.game
        g.schedule('backup', 0)
        plan = g.plan
        t = plan.started
        self.assertIsNone(g.state()['plan']['remaining'])
        g.snapshot['players'] = []
        g.peers['Bob'] = object()
        self.assertEqual(g.state()['connecting'], 1)
        g.advance_plan(t + 20)
        self.assertIsNone(plan.remaining(t + 20))
        g.peers.clear()
        g.advance_plan(t + 22)
        self.assertEqual(plan.remaining(t + 23), 9)
        g.active = t + 29
        g.advance_plan(t + 32)
        self.assertEqual(plan.remaining(t + 32), 10)
        g.advance_plan(t + 41)
        self.worker.assert_not_called()
        g.advance_plan(t + 42)
        self.assertIsNone(g.plan)
        self.assertEqual(g.status(), 'backup')
        self.assertEqual(self.worker.call_args.kwargs['args'], ('backup', ''))
        self.worker.return_value.start.assert_called_once()
        g.send.assert_not_called()

    def test_plan_is_bound_to_session_of_paper_and_has_unique_cancel_id(self):
        g = self.game
        g.schedule('restart', 60)
        first = g.plan.id
        with self.assertRaises(ValueError):
            g.task('off')
        with self.assertRaises(ValueError):
            g.schedule('off', 60)
        g.cancel_plan(first)
        self.assertIn('Отменено', g.send.call_args.args[0])
        g.schedule('off', 60)
        with self.assertRaises(ValueError):
            g.cancel_plan(first)
        self.assertIsNone(game.Game().plan)
        g.heartbeat -= 30
        g.advance_plan(g.plan.started + 60)
        self.assertIsNone(g.plan)
        self.worker.assert_not_called()

    def test_slow_launch_warns_and_late_heartbeat_recovers_without_killing_java(self):
        g = self.game
        g.heartbeat = 0
        g.started = time.monotonic()
        self.assertEqual(g.status(), 'starting')
        g.started -= game.START_TIMEOUT + 1
        self.assertEqual(g.status(), 'stale')
        self.assertIn('Chank', g.state()['fault'])
        g.proc.terminate.assert_not_called()
        g.heartbeat_data(dict(tiles={}, players=[], spawnX=0, spawnZ=0))
        self.assertEqual(g.status(), 'online')
        self.assertEqual(g.state()['fault'], '')

    def test_deadline_and_warnings_are_not_repeated(self):
        g = self.game
        g.schedule('restart', 600)
        t = g.plan.started
        for elapsed in [1, 299, 300, 301, 541, 542, 570, 571, 590, 591, 599]:
            g.advance_plan(t + elapsed)
        notices = [json.loads(c.args[0].removeprefix('minecraft:tellraw @a '))[-1]['text']
                   for c in g.send.call_args_list]
        self.assertEqual(len(notices), 5)
        for text, remaining in zip(notices, ['10 мин', '5 мин', '59 с', '30 с', '10 с']):
            self.assertIn(remaining, text)
        self.worker.assert_not_called()
        g.rules.busy = True
        g.advance_plan(t + 600)
        self.assertEqual(g.plan.remaining(t + 600), 0)
        self.worker.assert_not_called()
        g.rules.busy = False
        g.advance_plan(t + 602)
        self.assertIsNone(g.plan)
        self.worker.return_value.start.assert_called_once()

    def test_deadline_does_not_gain_a_second_at_float_boundary(self):
        start = 1023.12345671
        plan = game.Plan('restart', 600, started=start)
        for elapsed in (0, 300, 540, 570, 590, 600):
            self.assertEqual(plan.remaining(start + elapsed), 600 - elapsed)

    def test_bad_action_or_delay(self):
        for delay in (1, -60, None, False, '60', 60.0, 3600):
            with self.assertRaises(ValueError):
                Plan('restart', delay)
        for op in ('command', 'restore', 'start', 'sleep'):
            with self.assertRaises(ValueError):
                Plan(op, 0)

    def test_only_new_players_receive_catch_up_notice(self):
        g = self.game
        g.snapshot['players'] = []
        g.schedule('off', 300)
        t = g.plan.started
        g.send.assert_not_called()
        g.snapshot['players'].append({'name': 'Alice'})
        g.advance_plan(t + 10)
        g.snapshot['players'].append({'name': 'Bob'})
        g.advance_plan(t + 20)
        g.advance_plan(t + 22)
        self.assertEqual(g.send.call_count, 2)
        self.assertTrue(g.send.call_args.args[0].startswith('minecraft:tellraw Bob '))
        g.snapshot['players'].clear()
        g.cancel_plan(g.plan.id)
        self.assertEqual(g.send.call_count, 2)
