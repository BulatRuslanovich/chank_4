from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

import game
from links import make_link
import worldzip
from world_slot import WorldRestore


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for key, path in [('ROOT', root), ('GAME', root/'game'), ('BACKUPS', root/'backups')]:
            self.enterContext(patch.object(game, key, path))
        self.game = game.Game()
        self.level = game.GAME/'world/level.dat'
        self.level.parent.mkdir()
        self.level.write_bytes(b'current world')
        self.path = game.BACKUPS / 'world-test.zip'

    def test_check_archive_does_not_change_the_world(self):
        with ZipFile(self.path, 'w') as archive:
            archive.writestr('world/level.dat', b'previous')
        report = self.game.inspect(self.path.name)
        self.assertIn('level.dat', report.pop('blocked'))
        self.assertEqual(report, dict(size=8, files=1, atlas=False))
        self.assertEqual(self.level.read_bytes(), b'current world')
        self.assertEqual(self.game.status(), 'sleep')
        link = self.path.with_name('world-link.zip')
        make_link(self, link, self.path)
        for name in (link.name, '../backups/' + self.path.name, str(self.path)):
            with self.assertRaises(ValueError):
                self.game.inspect(name)

    def test_bad_crc_blocks_restore_before_rotation(self):
        with ZipFile(self.path, 'w') as archive:
            archive.writestr('world/level.dat', b'previous')
        self.path.write_bytes(self.path.read_bytes().replace(b'previous', b'badbytes'))
        with self.assertRaises(ValueError):
            self.game.inspect(self.path.name)
        with self.assertRaises(ValueError):
            game.restore(self.path.name, 2)
        self.assertEqual(game.archives(), [self.path])
        self.assertEqual(self.level.read_bytes(), b'current world')

    def test_expanded_size_checked_before_crc_pass(self):
        with ZipFile(self.path, 'w') as archive:
            archive.writestr('world/level.dat', b'previous')
        with ZipFile(self.path) as archive, patch.object(archive, 'testzip') as check:
            with self.assertRaisesRegex(ValueError, 'места'):
                worldzip.verify(archive, capacity=7)
            check.assert_not_called()

    def test_invalid_layout(self):
        link = ZipInfo('world/symlink')
        link.external_attr = 0o120777 << 16
        for entry in ['world/../other', 'config.yml', 'world/level.dat/f', 'world/a+b', link]:
            with ZipFile(self.path, 'w') as archive:
                archive.writestr('world/level.dat', b'previous')
                archive.writestr(entry, b'x')
            if entry == 'world/a+b':
                # Windows normalizes backslashes when it writes ZIP entries.
                self.path.write_bytes(self.path.read_bytes().replace(b'world/a+b', b'world/a\\b'))
            with self.assertRaises(ValueError):
                self.game.inspect(self.path.name)

    def test_failed_check_preserves_existing_copies(self):
        before = game.backup(2), game.backup(2)
        with patch.object(worldzip, 'check', side_effect=ValueError('CRC')), self.assertRaises(ValueError):
            game.backup(2)
        self.assertEqual(set(before), {p.name for p in game.BACKUPS.iterdir()})

    def test_incomplete_scan_and_symlinks_do_not_publish_or_rotate(self):
        name = game.backup(1)
        with patch.object(Path, 'iterdir', side_effect=PermissionError('unreadable')), self.assertRaises(PermissionError):
            game.backup(1)
        make_link(self, self.level.with_name('outside.dat'), self.level)
        with self.assertRaisesRegex(ValueError, 'ссылка'):
            game.backup(1)
        self.assertEqual([p.name for p in game.BACKUPS.iterdir()], [name])

    def test_interrupted_restore_returns_original_roots_and_preserves_plugin_data(self):
        plugin = game.GAME / 'plugins/settings'
        plugin.parent.mkdir()
        plugin.write_bytes(b'keep')
        end = game.GAME / 'world_the_end'
        end.mkdir()
        (end / 'region').write_bytes(b'original end')
        for count in range(4):
            with self.subTest(count=count):
                slot = WorldRestore(game.GAME)
                slot.begin()
                slot.previous.mkdir()
                for world in ('world', 'world_nether'):
                    incoming = slot.candidate / world
                    incoming.mkdir(parents=True)
                    (incoming / 'level.dat').write_bytes(b'new')
                for world in worldzip.WORLDS[:count]:
                    slot.install_root(world)
                self.assertTrue(WorldRestore(game.GAME).recover())
                self.assertFalse(WorldRestore(game.GAME).recover())
                self.assertEqual(self.level.read_bytes(), b'current world')
                self.assertFalse((game.GAME / 'world_nether').exists())
                self.assertEqual((end / 'region').read_bytes(), b'original end')
                self.assertEqual(plugin.read_bytes(), b'keep')

    def test_failure_after_first_rename_recovers_before_loading_world(self):
        slot = WorldRestore(game.GAME)
        slot.begin()
        slot.previous.mkdir()
        self.level.parent.rename(slot.previous / 'world')
        self.assertFalse(self.level.exists())
        recovered = game.Game()
        self.assertTrue(recovered.cfg['audit'][0][1].startswith('Прерванное восстановление'))
        self.assertEqual(self.level.read_bytes(), b'current world')
        self.assertFalse(slot.stage.exists())

    def test_partial_extraction_is_discarded_without_moving_the_live_tree(self):
        name = game.backup(5)
        with patch.object(ZipFile, 'extractall', side_effect=OSError('full')), self.assertRaises(OSError):
            game.restore(name, 5)
        self.assertEqual(self.level.read_bytes(), b'current world')
        WorldRestore(game.GAME).check_free()

    def test_bookmarked_copies_are_outside_rotation_including_restore(self):
        g = self.game
        pinned = game.backup(2)
        g.bookmark(pinned, '  Дом у реки  ')
        saved = game.Game().state()['savedBackups']
        self.assertEqual(saved, {pinned: 'Дом у реки'})
        self.level.write_bytes(b'changed')
        for _ in range(4):
            previous = game.backup(2, saved=saved)
        self.assertEqual(len(game.archives()), 3)
        game.restore(previous, 2, saved=saved)
        self.assertTrue(game.find_archive(pinned).exists())
        self.assertTrue(game.find_archive(previous).exists())
        game.restore(pinned, 2, saved=saved)
        self.assertEqual(self.level.read_bytes(), b'current world')
        self.assertEqual(len(game.archives()), 3)
        g.bookmark(pinned, '')
        game.backup(2, saved=g.state()['savedBackups'])
        self.assertEqual(len(game.archives()), 2)
        with self.assertRaises(ValueError):
            game.find_archive(pinned)
