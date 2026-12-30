from dataclasses import asdict, replace
from io import BytesIO
import gzip
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError
from zipfile import ZipFile

import game
import minecraft
import paper
from paper_fixtures import distribution, level
import versions
from world_slot import WorldSlot
import world_version


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.target, self.data = distribution()
        self.path = self.root / self.target.filename

    def test_only_stable_publisher_files(self):
        build = self.target
        artifact = dict(name=build.filename, size=build.size, url=build.url, checksums={'sha256': build.sha256})
        entry = dict(channel='STABLE', id=build.build, downloads={'server:default': artifact})
        releases = [dict(channel='ALPHA'), entry, dict(channel='BETA')]
        with patch.object(paper, 'catalog_json', return_value=releases) as api:
            self.assertEqual(paper.stable('26.2'), [build])
            api.assert_called_once_with(paper.API + '/versions/26.2/builds')
            with self.assertRaises(ValueError):
                paper.stable('26.1')
            artifact.update(url='https://invalid.invalid/paper.jar')
            with self.assertRaises(ValueError):
                paper.stable('26.2')
            artifact.update(url=build.url, name='../paper.jar')
            with self.assertRaises(ValueError):
                paper.stable('26.2')

    def test_catalog_blocks_unverified_versions_and_previews(self):
        source = {'versions': {'26': ['26.9', '26.3', '26.2', '26.0', '26.3-pre1']}}
        with patch.object(paper, 'catalog_json', return_value=source), patch.object(
                paper, 'stable', side_effect=lambda v: [self.target] if v == '26.2' else []):
            builds, blocked = paper.catalog()
        self.assertEqual(builds, [self.target])
        self.assertEqual(set(blocked), {'26.9', '26.3', '26.0'})

    def test_temporary_connect_failure_retries_once_but_refusals_do_not(self):
        with patch.object(paper, 'build_opener') as build, patch.object(paper.time, 'sleep') as delay:
            connect = build.return_value.open
            connect.side_effect = [URLError(TimeoutError()), BytesIO(b'{}')]
            self.assertEqual(paper.catalog_json(paper.API), {})
            self.assertEqual(connect.call_count, 2)
            delay.assert_called_once_with(1)
            connect.reset_mock()
            connect.side_effect = ConnectionResetError()
            with self.assertRaises(ConnectionResetError):
                paper.catalog_json(paper.API)
            self.assertEqual(connect.call_count, 2)
            for failure in (HTTPError(paper.API, 429, 'Limited', {}, None),
                            HTTPError(paper.API, 403, 'Denied', {}, None), URLError('certificate')):
                connect.reset_mock()
                connect.side_effect = failure
                with self.assertRaises(URLError):
                    paper.catalog_json(paper.API)
                if isinstance(failure, HTTPError):
                    self.assertTrue(failure.closed)
                self.assertIn('PaperMC', versions.operation_error(failure))
                connect.assert_called_once()

    def test_invalid_catalog_response_has_a_readable_error(self):
        with patch.object(paper, 'request', return_value=BytesIO(b'<html>')):
            with self.assertRaisesRegex(ValueError, 'PaperMC'):
                paper.catalog_json(paper.API)

    def test_bounded_verified_atomic_install(self):
        for bad in [dict(build=True), dict(size=2**31), dict(sha256='xyz'), dict(minecraft='../26.2')]:
            with self.assertRaises(ValueError):
                replace(self.target, **bad)
        self.path.write_bytes(b'old')
        for bad in [b'', self.data[:-1], self.data + b'!', b'?'*len(self.data)]:
            with patch.object(paper, 'request', return_value=BytesIO(bad)), self.assertRaises(ValueError):
                self.target.install(self.path)
            self.assertEqual(self.path.read_bytes(), b'old')
            self.assertEqual(list(self.root.iterdir()), [self.path])
        progress = []
        with patch.object(paper, 'request', return_value=BytesIO(self.data)) as request:
            self.target.install(self.path, progress.append)
            self.target.install(self.path)
            request.assert_called_once_with(self.target.url)
        self.assertEqual(progress, [len(self.data)])
        self.assertEqual(self.path.read_bytes(), self.data)
        self.path.write_bytes(b'!'*len(self.data))
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            self.target.verify(self.path)

    def test_paperclip_dependency_is_pinned_before_making_a_request(self):
        self.assertEqual(set(minecraft.SERVERS), set(paper.RELEASES))
        server = minecraft.SERVERS['26.2']
        for context in ('', f'{server.sha256}\thttps://example.invalid/server.jar\tmojang_26.2.jar',
                        f'{server.sha256}\t{server.url}\tmojang_26.3.jar'):
            with ZipFile(self.path, 'w') as bundle:
                bundle.writestr('META-INF/download-context', context)
            with patch.object(paper, 'request') as fetch:
                with self.assertRaisesRegex(ValueError, 'Minecraft'):
                    minecraft.prefetch(self.path, '26.2', self.root, Mock())
                fetch.assert_not_called()

    def test_minecraft_prefetch_preserves_live_cache_and_validates_replacements(self):
        raw = b'test server jar'
        server = minecraft.ServerJar(len(raw), '0' * 40, hashlib.sha256(raw).hexdigest())
        name = 'mojang_26.2.jar'
        with ZipFile(self.path, 'w') as bundle:
            bundle.writestr('META-INF/download-context', f'{server.sha256}\t{server.url}\t{name}')
        live = self.root / 'cache' / name
        live.parent.mkdir()
        live.write_bytes(b'old')
        progress = Mock()
        with patch.dict(minecraft.SERVERS, {'26.2': server}), patch.object(paper, 'request') as fetch:
            for bad in (b'', raw[:-1], raw + b'!', b'!' * len(raw)):
                fetch.return_value = BytesIO(bad)
                with self.assertRaises(ValueError):
                    minecraft.prefetch(self.path, '26.2', self.root, progress)
                self.assertFalse((self.root / name).exists())
                self.assertEqual(live.read_bytes(), b'old')
            fetch.reset_mock()
            fetch.return_value = BytesIO(raw)
            replacement = minecraft.prefetch(self.path, '26.2', self.root, progress)
            self.assertEqual(live.read_bytes(), b'old')
            self.assertEqual(replacement.read_bytes(), raw)
            self.assertEqual(minecraft.prefetch(self.path, '26.2', self.root, progress), replacement)
            replacement.replace(live)
            self.assertIsNone(minecraft.prefetch(self.path, '26.2', self.root, progress))
            fetch.assert_called_once_with(server.url)
            progress.assert_called_with(len(raw), len(raw))

    def test_level_identity_must_be_consistent(self):
        actual = world_version.read_level(BytesIO(level()))
        self.assertEqual(actual, world_version.WorldVersion('26.2', 135))
        actual.check(self.target, exact=True)
        for data in [b'garbage', level()[:-4], level(snapshot=True), level(series='experimental'),
                     level(data=1000), level('26.10'), level(server='Paper/26.3-123-test'),
                     level(server='unidentified'), gzip.compress(b'!'*(world_version.MAX_LEVEL+1))]:
            with self.assertRaisesRegex(ValueError, 'level.dat'):
                world_version.read_level(BytesIO(data))
        for newer in [level(build=136), level('26.3', 1)]:
            with self.assertRaisesRegex(ValueError, 'новее'):
                world_version.read_level(BytesIO(newer)).check(self.target)
        future, _ = distribution('26.3', 278)
        actual.check(future)
        with self.assertRaisesRegex(ValueError, 'Копия'):
            actual.check(future, exact=True)

    def test_health_needs_exact_runtime_plugins_dimensions_and_chunky(self):
        plugins = {'Chank': '1.7', 'Chunky': '1.5.123'}
        snapshot = dict(runtime=dict(minecraft='26.2', build=135, java=25),
                        enabledPlugins=plugins, dimensions=['overworld','the_nether','the_end'])
        self.assertFalse(versions.startup_error(snapshot, self.target, plugins, True))
        for change in (dict(runtime={}), dict(dimensions=['overworld']),
                       dict(enabledPlugins={'Chank':'1.6'}), dict(enabledPlugins=plugins | {'X': '1'})):
            self.assertTrue(versions.startup_error(snapshot | change, self.target, plugins, True))
        self.assertTrue(versions.startup_error(snapshot, self.target, plugins, False))


class SwitchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for key, path in [('ROOT', self.root), ('GAME', self.root / 'game'), ('BACKUPS', self.root / 'backups'),
                          ('VERSIONS', self.root / 'versions.json')]:
            self.enterContext(patch.object(game, key, path))
        self.enterContext(patch.dict(os.environ, EULA='true'))
        self.enterContext(patch.object(versions, 'verify_bundle'))
        self.prefetch = self.enterContext(patch.object(minecraft, 'prefetch', return_value=None))
        self.enterContext(patch.object(paper, 'java_version', return_value=25))
        self.old, old_jar = distribution()
        self.new, new_jar = distribution('26.3', 278)
        game.VERSIONS.write_text(json.dumps({'seed': asdict(self.old)}))
        self.g = game.Game()
        self.v = self.g.paper
        self.v.directory.mkdir()
        self.v.path(self.new).write_bytes(new_jar)
        self.v.path(self.old).write_bytes(old_jar)
        self.v.java = 25
        self.v.builds = [self.new, self.old]
        self.v.verified = set(self.v.builds)
        self.level = game.GAME / 'world/level.dat'
        self.level.parent.mkdir()
        self.level.write_bytes(level())
        self.marker = self.level.with_name('player.dat')
        self.marker.write_bytes(b'original')
        self.command = dict(command='switch', source='current', minecraft='26.3', build=278)

    def test_legacy_storage_never_silently_updates_on_new_image(self):
        migrated = versions.Versions(game.GAME, {'seed': asdict(self.new)})
        self.assertEqual(migrated.labels()['Minecraft'], '26.2')
        with self.assertRaisesRegex(ValueError, 'Версии сервера'):
            migrated.launch_jar()
        self.assertFalse((game.GAME / versions.MANIFEST).exists())
        self.assertEqual(self.marker.read_bytes(), b'original')

    def test_copy_reports_release_and_blocks_cross_version_restore(self):
        name = game.backup(5)
        report = self.g.inspect(name)
        self.assertNotIn('blocked', report)
        self.assertEqual((report['minecraft'], report['build']), ('26.2', 135))
        self.v.selected = self.new
        self.assertIn('Копия', self.g.inspect(name)['blocked'])

    def test_split_dimensions_must_confirm_the_same_version(self):
        nether = game.GAME / 'world_nether'
        nether.mkdir()
        (nether / 'region.mca').write_bytes(b'test')
        for data in (None, level('26.3', 278), level('26.2', 136)):
            if data:
                (nether / 'level.dat').write_bytes(data)
            with self.assertRaisesRegex(ValueError, 'level.dat'):
                self.v.launch_jar()
            name = game.backup(5)
            self.assertIn('level.dat', self.g.inspect(name)['blocked'])
            with self.assertRaisesRegex(ValueError, 'level.dat'):
                with self.v.slot.source(game.find_archive(name), self.old):
                    self.fail('unexpected successful validation')
        (nether / 'level.dat').write_bytes(level())
        self.assertEqual(world_version.current(game.GAME).build, 135)

    def test_manifest_wins_over_image_and_verifies_before_launch(self):
        self.v.launch_jar()
        other = versions.Versions(game.GAME, {'seed': asdict(self.new)})
        self.assertEqual(other.launch_jar(), self.v.path(self.old).resolve())
        self.level.write_bytes(level('26.3', 278))
        with self.assertRaisesRegex(ValueError, 'новее'):
            other.launch_jar()
        self.level.write_bytes(level())
        self.v.path(self.old).write_bytes(b'corrupt')
        with self.assertRaises(ValueError):
            other.launch_jar()

    def test_bad_manifest_leaves_panel_live_but_does_not_replace_server(self):
        path = game.GAME / versions.MANIFEST
        path.write_text('broken')
        other = game.Game()
        self.assertIn('манифест', other.fault)
        self.assertEqual(other.status(), 'error')
        self.assertEqual(other.versions['Minecraft'], '26.2')
        with self.assertRaisesRegex(ValueError, 'манифест'):
            other.paper.launch_jar()
        self.assertEqual(path.read_text(), 'broken')
        self.assertEqual(self.marker.read_bytes(), b'original')

    def test_worker_failure_releases_maintenance_and_upload_reservations(self):
        with patch('threading.Thread.start', side_effect=RuntimeError('out of threads')):
            with self.assertRaisesRegex(ValueError, 'фоновую'):
                self.v.command(self.g, self.command)
            self.assertFalse(self.g.discs.uploading.locked())
            self.assertFalse(self.v.operation)
            with self.assertRaisesRegex(ValueError, 'обслуживание'):
                self.g.task('backup')
        self.assertEqual(self.g.status(), 'sleep')
        self.assertFalse(self.g.phase)

    def test_reject_unsafe_commands_before_reservation(self):
        for change in (dict(build=True), dict(build=279), dict(source='unknown'), dict(source='archive'),
                       dict(minecraft='26.2', build=135)):
            with self.assertRaises(ValueError):
                self.v.command(self.g, self.command | change)
        self.v.java = 21
        with self.assertRaisesRegex(ValueError, 'Java'):
            self.v.command(self.g, self.command)
        self.v.java = 25
        plugins = game.GAME / 'plugins'
        plugins.mkdir()
        unknown = plugins / 'other.JAR'
        unknown.touch()
        with self.assertRaisesRegex(ValueError, 'other.JAR'):
            self.v.command(self.g, self.command)
        unknown.unlink()
        self.g.peers = {'visitor': object()}
        with self.assertRaisesRegex(ValueError, 'игроков'):
            self.v.command(self.g, self.command)
        self.g.peers.clear()
        self.g.delivery.pending = {'sent': True}
        with self.assertRaisesRegex(ValueError, 'выдачи'):
            self.v.command(self.g, self.command)
        self.g.delivery.pending = None
        self.g.generation.job = {'state':'paused'}
        with self.assertRaisesRegex(ValueError, 'Chunky'):
            self.v.command(self.g, self.command)
        self.assertFalse(self.g.job)
        self.assertFalse(self.g.discs.uploading.locked())

    def test_pending_plugins_in_custom_bukkit_update_directory_are_checked_before_switch(self):
        config = game.GAME / 'bukkit.yml'
        config.write_text('settings:\n  update-folder: incoming\n')
        incoming = game.GAME / 'plugins/incoming'
        incoming.mkdir(parents=True)
        self.assertEqual(self.v.issues(self.g, self.new.minecraft), [])
        (incoming / 'Chank.jar').touch()
        with self.assertRaisesRegex(ValueError, 'Chank.jar'):
            self.v.command(self.g, self.command)
        self.assertFalse(self.g.job)
        for value in ('../outside', '/tmp', '.', '[one,two]', '42', 'oops: 0'):
            config.write_text('settings:\n  update-folder: ' + value)
            self.assertTrue(self.v.issues(self.g, self.new.minecraft))

    def test_switch_owns_maintenance_and_upload_until_worker_finishes(self):
        with patch('threading.Thread') as thread:
            self.v.command(self.g, self.command)
            thread.return_value.start.assert_called_once()
            self.assertEqual(self.g.status(), 'switching')
            self.assertTrue(self.g.discs.uploading.locked())
            with self.assertRaises(ValueError):
                self.g.task('backup')
            with self.assertRaises(ValueError):
                self.g.start()
            with self.assertRaises(ValueError):
                self.v.command(self.g, self.command)
        with patch.object(self.v, 'switch', side_effect=ValueError('bad')):
            self.v.worker(self.g, 'switch', self.command, self.new)
        self.assertEqual(self.v.error, 'bad')
        self.assertFalse(self.g.discs.uploading.locked())
        self.assertFalse(self.g.job)

    def test_interruption_at_each_rename_restores_original(self):
        for step in (0, 1, 2):
            slot = WorldSlot(game.GAME)
            slot.prepare(self.new, 'current')
            (slot.candidate / 'world/player.dat').write_bytes(b'trial')
            if step >= 1:
                game.GAME.rename(slot.previous)
            if step == 2:
                slot.candidate.rename(game.GAME)
            self.assertTrue(WorldSlot(game.GAME).recover())
            self.assertEqual(self.marker.read_bytes(), b'original')
            self.assertFalse(slot.stage.exists())
            self.assertFalse(slot.retired.exists())

    def test_interrupted_cleanup_keeps_committed_tree(self):
        slot = self.v.slot
        slot.prepare(self.new, 'fresh')
        slot.activate()
        slot.commit()
        self.assertFalse(WorldSlot(game.GAME).recover())
        self.assertFalse(self.marker.exists())
        self.assertFalse(slot.retired.exists())

    def test_unknown_staging_tree_is_never_deleted(self):
        slot = self.v.slot
        slot.stage.mkdir()
        slot.marker.write_text('unrelated')
        with self.assertRaises(ValueError):
            slot.recover()
        with self.assertRaises(ValueError):
            self.v.command(self.g, self.command)
        self.assertEqual(slot.marker.read_text(), 'unrelated')

    def test_bad_target_or_backup_keeps_world(self):
        self.level.write_bytes(level('26.3', 278))
        name = game.backup(5)
        with self.assertRaisesRegex(ValueError, 'Копия'):
            self.v.switch(self.g, dict(source='archive', archive=name), self.old)
        self.g.operate('restore', name)
        self.assertIn('Копия', self.g.fault)
        self.assertEqual(len(game.archives()), 1)
        with self.assertRaisesRegex(ValueError, 'новее'):
            self.v.switch(self.g, dict(source='current'), self.old)
        self.assertEqual(self.marker.read_bytes(), b'original')

    def test_capacity_is_checked_before_downtime(self):
        self.g.proc = Mock()
        self.g.stop_process = Mock()
        with patch('world_slot.shutil.disk_usage', return_value=Mock(free=1)):
            with self.assertRaisesRegex(ValueError, 'Освободи'):
                self.v.switch(self.g, self.command, self.new)
        self.g.stop_process.assert_not_called()
        self.assertFalse(game.archives())
        self.assertEqual(self.marker.read_bytes(), b'original')

    def test_mojang_outage_does_not_stop_paper_or_rotate_backups(self):
        self.g.proc = Mock()
        self.g.stop_process = Mock()
        self.prefetch.side_effect = ValueError('Mojang unavailable')
        with self.assertRaisesRegex(ValueError, 'Mojang'):
            self.v.switch(self.g, self.command, self.new)
        self.g.stop_process.assert_not_called()
        self.assertFalse(game.archives())
        self.assertEqual(self.marker.read_bytes(), b'original')
        self.assertFalse(self.v.slot.stage.exists())

    def test_invalid_cached_jar_is_unmarked_for_repair_before_stopping(self):
        self.g.proc = Mock()
        self.g.stop_process = Mock()
        path = self.v.path(self.new)
        path.write_bytes(b'!' * path.stat().st_size)
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            self.v.switch(self.g, self.command, self.new)
        self.g.stop_process.assert_not_called()
        self.assertNotIn(self.new, self.v.verified)
        self.assertFalse(game.archives())
        self.assertEqual(self.marker.read_bytes(), b'original')

    def test_failed_install_keeps_old_files_and_pinned_backup(self):
        def launch(upgrading=False):
            self.assertTrue(upgrading)
            self.assertTrue(self.g.cfg['savedBackups'])
            self.assertEqual(self.v.launch_jar(upgrading), self.v.path(self.new).resolve())
            self.marker.write_bytes(b'incompatible')
            self.level.write_bytes(level('26.3', 278))
            raise ValueError('startup error')

        self.g.launch = launch
        with self.assertRaisesRegex(ValueError, 'startup error'):
            self.v.switch(self.g, self.command, self.new)
        self.assertEqual(self.marker.read_bytes(), b'original')
        self.assertEqual(self.v.selected, self.old)
        self.assertEqual(self.g.status(), 'sleep')
        self.assertFalse(self.v.slot.stage.exists())
        name, = self.g.cfg['savedBackups']
        with ZipFile(game.find_archive(name)) as archive:
            self.assertEqual(archive.read('world/player.dat'), b'original')

    def test_switch_saves_cold_copy_and_only_commits_after_health(self):
        runtime = self.v.directory / 'mojang_26.3.jar'
        runtime.write_bytes(b'verified')
        self.prefetch.return_value = runtime

        def launch(upgrading=False):
            self.assertTrue(upgrading)
            self.assertEqual((game.GAME / 'cache' / runtime.name).read_bytes(), b'verified')
            self.assertFalse((self.v.slot.previous / 'cache' / runtime.name).exists())
            self.assertTrue(self.v.slot.previous.is_dir())
            self.assertTrue(self.g.cfg['savedBackups'])
            self.level.write_bytes(level('26.3', 278))
            self.g.proc = Mock()
            self.g.proc.poll.return_value = None
            self.g.heartbeat = time.monotonic()

        self.g.launch = launch
        with patch.object(self.v, 'wait_ready') as ready:
            self.v.switch(self.g, self.command, self.new)
            ready.assert_called_once_with(self.g, self.new)
        self.assertEqual(self.v.selected, self.new)
        self.assertEqual(self.marker.read_bytes(), b'original')
        self.assertEqual(versions.manifest(game.GAME / versions.MANIFEST), self.new)
        self.assertEqual(self.g.cfg['mode'], 'running')
        self.assertFalse(self.v.slot.stage.exists())
        self.assertFalse(self.v.slot.retired.exists())
        with self.assertRaisesRegex(ValueError, 'новее'):
            self.v.command(self.g, dict(command='switch', source='current', minecraft='26.2', build=135))

    def test_archive_cannot_extract_anything_outside_world(self):
        path = game.BACKUPS / 'world-test.zip'
        with ZipFile(path, 'w') as archive:
            archive.writestr('world/level.dat', level())
            archive.writestr('world/../plugins/backdoor.jar', b'bad')
        with self.assertRaises(ValueError):
            with self.v.slot.source(path, self.old):
                self.fail('unexpected successful validation')
        self.assertEqual(self.marker.read_bytes(), b'original')
