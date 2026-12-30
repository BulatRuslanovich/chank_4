from copy import deepcopy
import json
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import configuration
import generation
from links import make_link
import motd
import proxy
import store


class Sandbox(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.store = store.Store(self.root/'panel.json')


class ChunkyTests(Sandbox):
    start = dict(command='start', dimension='the_nether', shape='rectangle', x=-80, z=20, radius=32,
                 radiusZ=48, limit=10, pauseWithPlayers=True)

    def setUp(self):
        super().setUp()
        self.game = SimpleNamespace(status=lambda:'online', closing=False, occupied=Mock(return_value=False),
                                    plan=None, snapshot={'tps':20, 'enabledPlugins':{'Chunky':'1.5.123'}})
        self.file = self.root / 'generation.json'
        self.g = generation.Generation(self.file, self.store)
        self.g.exchange({'active':False}, self.game)
        self.storage = SimpleNamespace(free=100*1024**3)
        self.enterContext(patch('generation.shutil.disk_usage', return_value=self.storage))

    def test_area_rejects_bad_inputs_and_reserves_disk(self):
        for bad in (dict(radius=15), dict(radiusZ=10001), dict(radius=True), dict(limit=0),
                    dict(limit=101), dict(pauseWithPlayers=1), dict(shape='octagon'), dict(x=-29999984),
                    dict(dimension='custom'), dict(z=29999984), dict(z=3.0)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                generation.area(self.start | bad)
        self.assertEqual(generation.required_space(self.start), generation.RESERVE+35*65536)
        self.storage.free = generation.RESERVE
        with self.assertRaisesRegex(ValueError, 'места'):
            self.g.control(self.game, self.start)
        self.assertFalse(self.g.unfinished)

    def running(self):
        self.g.control(self.game, self.start)
        first = self.g.exchange({'active':False}, self.game)
        self.assertEqual(first, self.g.exchange({'active':False}, self.game))
        self.assertEqual(first['op'], 'start')
        self.assertTrue(self.g.busy)
        report = dict(id=first['id'], state='running', active=True, chunks=4, percent=11.4, rate=8.2, eta=6)
        self.assertIsNone(self.g.exchange(report, self.game))
        return report

    def test_idempotent_delivery_saved_pause_resume_and_cancel(self):
        self.running()
        current = self.g.job['task']
        with self.assertRaisesRegex(ValueError, 'изменилась'):
            self.g.control(self.game, dict(command='pause', task='previous'))
        self.g.control(self.game, dict(command='pause', task=current))
        self.g.exchange(dict(id=self.g.pending['id'], active=False, state='paused', chunks=6), self.game)
        self.assertFalse(self.g.busy)
        self.assertTrue(self.g.unfinished)
        g = generation.Generation(self.file, self.store)
        self.assertEqual(g.job['chunks'], 6)
        self.assertFalse(g.available)
        g.exchange({'active':False}, self.game)
        g.control(self.game, dict(command='resume', task=current))
        self.assertEqual(g.pending['dimension'], 'the_nether')
        g.exchange(dict(id=g.pending['id'], active=True, state='running', chunks=7), self.game)
        g.control(self.game, dict(command='cancel', task=current))
        g.exchange(dict(id=g.pending['id'], active=False, state='cancelled', chunks=8), self.game)
        self.assertFalse(g.unfinished)
        self.assertEqual(json.loads(self.file.read_bytes())['state'], 'cancelled')

    def test_restart_never_reissues_start(self):
        self.running()
        restarted = generation.Generation(self.file, self.store)
        self.assertEqual(restarted.job['state'], 'paused')
        self.assertIsNone(restarted.exchange(dict(active=False), self.game))
        self.assertFalse(restarted.busy)
        self.assertTrue(restarted.unfinished)

    def test_automatic_pause_when_connecting(self):
        report = self.running()
        self.game.occupied.return_value = True
        self.assertEqual(self.g.exchange(report, self.game)['op'], 'pause')
        self.assertIn('игрок', self.g.job['reason'])

    def test_automatic_pause_after_sustained_low_tps(self):
        report = self.running()
        self.game.snapshot['tps'] = 14
        for _ in range(2):
            self.assertIsNone(self.g.exchange(report, self.game))
        self.assertEqual(self.g.exchange(report, self.game)['op'], 'pause')

    def test_low_disk_pauses_even_without_players(self):
        report = self.running()
        self.storage.free = generation.RESERVE-1
        self.assertEqual(self.g.exchange(report, self.game)['op'], 'pause')

    def test_external_task_holds_sleep_and_cannot_be_cancelled(self):
        self.g.exchange(dict(active=True, id='other'), self.game)
        self.assertTrue(self.g.busy)
        for command in [self.start, dict(command='cancel', task='other')]:
            with self.assertRaises(ValueError):
                self.g.control(self.game, command)
        self.g.exchange(dict(active=False, id='other'), self.game)
        self.assertFalse(self.g.busy)

    def test_completion_updates_idle_time_and_does_not_repeat(self):
        report = self.running()
        completed = report | dict(state='completed', percent=100, active=False)
        self.g.exchange(completed, self.game)
        self.assertGreater(self.game.active, time.monotonic()-1)
        self.assertFalse(self.g.unfinished)
        self.g.exchange(completed, self.game)
        self.assertEqual(len([s for _,s in self.store.data['audit'] if 'завершена' in s]), 1)

    def test_resume_blocker_matches_control_and_still_allows_cancel(self):
        self.running()
        task = self.g.job['task']
        self.g.control(self.game, dict(command='pause', task=task))
        self.g.exchange(dict(id=self.g.pending['id'], active=False, state='paused', chunks=7), self.game)
        for mspt, tps, players, free, expected in [
                (51, 20, False, generation.RESERVE, '50 мс'),
                (30, 16, False, generation.RESERVE, '17 TPS'),
                (30, 20, True, generation.RESERVE, 'игроков'),
                (30, 20, False, 0, 'места')]:
            self.game.snapshot.update(mspt=mspt, tps=tps)
            self.game.occupied.return_value = players
            self.storage.free = free
            reason = self.g.view(self.game, free)['resumeBlocked']
            self.assertIn(expected, reason)
            with self.assertRaises(ValueError) as ctx:
                self.g.control(self.game, dict(command='resume', task=task))
            self.assertEqual(str(ctx.exception), reason)
        self.g.control(self.game, dict(command='cancel', task=task))
        self.assertEqual(self.g.pending['op'], 'cancel')

    def test_only_own_active_job_can_be_paused_alongside_an_external_task(self):
        report = self.running()
        self.g.exchange(report | dict(external=True), self.game)
        self.assertTrue(self.g.external)
        self.assertTrue(self.g.owns_active)
        self.g.control(self.game, dict(command='pause', task=self.g.job['task']))
        self.g.exchange(dict(id=self.g.pending['id'], state='paused', active=False, external=True), self.game)
        self.assertTrue(self.g.busy)
        self.assertFalse(self.g.owns_active)
        with self.assertRaisesRegex(ValueError, 'другая задача'):
            self.g.control(self.game, dict(command='cancel', task=self.g.job['task']))

    def test_late_start_acknowledgement_is_reconciled_without_issuing_two_jobs(self):
        self.g.control(self.game, self.start)
        request = self.g.pending.copy()
        self.g.deadline = 0
        self.g.exchange(None, self.game)
        self.assertEqual(self.g.job['state'], 'paused')
        self.assertIsNone(self.g.pending)
        self.g.exchange(dict(id=request['id'], state='running', active=True, chunks=4), self.game)
        self.assertTrue(self.g.owns_active)
        self.assertEqual(self.g.job['state'], 'running')
        self.g.control(self.game, dict(command='pause', task=self.g.job['task']))
        self.assertEqual(self.g.pending['op'], 'pause')

    def test_failed_resume_does_not_consume_the_previous_completion_event(self):
        self.running()
        self.g.stopped()
        self.g.exchange({'active': False}, self.game)
        self.g.control(self.game, dict(command='resume', task=self.g.job['task']))
        report = dict(id=self.g.pending['id'], state='completed', active=False,
                      chunks=100, percent=100, error='Нет сохранённой задачи')
        for _ in range(3):
            self.g.exchange(report, self.game)
        self.assertTrue(self.g.unfinished)
        self.assertEqual(self.g.job['state'], 'paused')
        self.assertEqual(self.g.job['chunks'], 4)
        self.assertEqual(self.g.job['reason'], report['error'])

    def test_cancel_after_restart_keeps_count_and_surfaces_the_adapters_notice(self):
        self.running()
        self.g.stopped()
        self.g.exchange({'active': False}, self.game)
        self.g.control(self.game, dict(command='cancel', task=self.g.job['task']))
        report = dict(id=self.g.pending['id'], state='cancelled', active=False,
                      chunks=0, percent=0, notice='Другая область оставлена без изменений')
        for _ in range(2):
            self.g.exchange(report, self.game)
        self.assertFalse(self.g.unfinished)
        self.assertEqual(self.g.job['chunks'], 4)
        self.assertEqual(self.g.job['percent'], 11.4)
        self.assertEqual(self.g.job['reason'], report['notice'])
        self.assertEqual(len([s for _,s in self.store.data['audit'] if report['notice'] in s]), 1)


class WakeTests(Sandbox):
    def setUp(self):
        super().setUp()
        self.store.change('invite', 'Alice')
        self.game = SimpleNamespace(versions={'Minecraft':'26.2'}, store=self.store, peers={},
                                    status=lambda:'sleep', closing=False, start=Mock())

    def test_only_compatible_allowed_login_can_wake(self):
        self.assertIn('26.2', proxy.reserve(self.game, None, 777, 'Alice'))
        self.assertIn('доступа', proxy.reserve(self.game, None, 776, 'Other'))
        self.game.closing = True
        self.assertIn('занят', proxy.reserve(self.game, None, 776, 'Alice'))
        self.game.start.assert_not_called()
        self.assertFalse(self.game.peers)

    def test_start_failure_is_visible_only_to_admin_and_releases_login(self):
        self.game.start.side_effect = ValueError('Проверь манифест Paper')
        message = proxy.reserve(self.game, None, 776, 'Alice')
        self.assertIn('не запустился', message)
        self.assertNotIn('манифест', message)
        self.assertIn('манифест', self.game.fault)
        self.assertIn('манифест', self.store.data['audit'][0][1])
        self.assertFalse(self.game.peers)


class MotdTests(Sandbox):
    def test_gradient_and_proxy_sleep(self):
        cfg = deepcopy(motd.DEFAULT)
        cfg['name'].update(text='Мир', color='#004400', end='#ffffff', italic=True)
        cfg['sleep']['text'] = 'Ждём тебя'
        listing = proxy.listing('sleep', 0, cfg, '26.2')
        self.assertEqual(listing['version'], {'name':'26.2','protocol':776})
        pieces = listing['description']['extra']
        self.assertEqual(''.join(p['text'] for p in pieces), 'Мир\nСпит • Ждём тебя')
        self.assertEqual([p['color'] for p in pieces[:3]], ['#004400','#80a280','#ffffff'])
        self.assertTrue(all(p['bold'] and p['italic'] for p in pieces[:3]))
        for state, text in motd.STATES.items():
            self.assertEqual(motd.styled_lines(cfg, state)[1]['text'], text)

    def test_literal_config_and_original_retained(self):
        cfg = deepcopy(motd.DEFAULT)
        cfg['online']['text'] = '   <red>"Добро"\\пожаловать   '
        cfg = motd.validate(cfg)
        directory = self.root / 'MiniMOTD'
        directory.mkdir()
        (directory/'main.conf').write_text('custom')
        for _ in range(2):
            motd.install(self.root, cfg)
        self.assertEqual((directory/'main.conf.before-chank').read_text(), 'custom')
        text = (directory/'main.conf').read_text(encoding='utf8')
        config = json.loads(text.splitlines()[1].removeprefix('motds='))
        self.assertIn(r'\<red>"Добро"\\пожаловать', config[0]['line2'])
        icon = directory / 'icons' / (config[0]['icon'] + '.png')
        self.assertEqual(icon.read_bytes(), motd.ICON_PATH.read_bytes())

    def test_only_the_panel_icon_is_synced(self):
        icons = self.root / 'MiniMOTD/icons'
        icons.mkdir(parents=True)
        custom = icons / 'custom.png'
        custom.write_bytes(b'local image')
        icon = icons / 'chank4-panel.png'
        icon.write_bytes(b'previous image')
        motd.install(self.root, motd.DEFAULT)
        self.assertEqual(icon.read_bytes(), motd.ICON_PATH.read_bytes())
        self.assertEqual(custom.read_bytes(), b'local image')

    def test_icon_link_is_not_followed(self):
        icon = self.root / 'MiniMOTD/icons/chank4-panel.png'
        icon.parent.mkdir(parents=True)
        target = self.root / 'custom.png'
        target.write_bytes(b'local image')
        make_link(self, icon, target)
        with self.assertRaisesRegex(ValueError, 'ссылка'):
            motd.install(self.root, motd.DEFAULT)
        self.assertEqual(target.read_bytes(), b'local image')

    def test_invalid_lines(self):
        for bad in [dict(text='§c'), dict(text='one\ntwo'), dict(text=''), dict(text='a'*37),
                    dict(bold=1), dict(italic='yes'), dict(color='red'), dict(end='#123'), dict(tag='foo')]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                motd.validate(motd.DEFAULT | {'name':motd.DEFAULT['name'] | bad})


class FileTests(Sandbox):
    def test_validate_save_and_refuse_stale_edit(self):
        path = self.root/'bukkit.yml'
        path.write_text('foo: true\n')
        data = configuration.read(self.root, 'bukkit.yml')
        text = '# hello\nfoo: false\n'
        result = configuration.save(self.root, 'bukkit.yml', text, data['revision'])
        self.assertEqual(path.read_text(), text)
        self.assertEqual(path.with_suffix('.yml.bak').read_bytes(), data['text'].encode())
        self.assertNotEqual(data['revision'], result['revision'])
        with self.assertRaisesRegex(ValueError, 'изменился'):
            configuration.save(self.root, 'bukkit.yml', 'foo: 2', data['revision'])
        self.assertEqual(path.read_text(), text)

    def test_reject_invalid_ambiguous_documents(self):
        for text in ['x: [1,', 'x: 2\nx: 3', '---\nx: 1\n---\nb: 1', '- level', 'a: &a [1]\nb: *a',
                     'x: ' + '['*70 + ']'*70, 'y: ' + 'x'*configuration.MAX_BYTES]:
            with self.assertRaises(ValueError):
                configuration.validate(text)

    def test_password_reset_during_login(self):
        code = self.store.change('invite', 'Alice')['code']
        def reset(*_):
            self.store.change('reset', 'Alice')
            return True
        with patch.object(store, 'matches', side_effect=reset):
            self.assertFalse(self.store.authenticate('Alice', 'secret123', code))
        self.assertTrue(self.store.member('Alice')['pending'])
