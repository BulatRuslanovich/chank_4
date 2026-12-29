from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

import game
import worldzip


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
        self.assertEqual(self.game.inspect(self.path.name), dict(size=8, files=1, atlas=False))
        self.assertEqual(self.level.read_bytes(), b'current world')
        self.assertEqual(self.game.status(), 'sleep')
        link = self.path.with_name('world-link.zip')
        link.symlink_to(self.path)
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

    def test_invalid_layout(self):
        link = ZipInfo('world/symlink')
        link.external_attr = 0o120777 << 16
        for entry in ['world/../other', 'config.yml', 'world/level.dat/f', 'world/a\\b', link]:
            with ZipFile(self.path, 'w') as archive:
                archive.writestr('world/level.dat', b'previous')
                archive.writestr(entry, b'x')
            with self.assertRaises(ValueError):
                self.game.inspect(self.path.name)

    def test_failed_check_preserves_existing_copies(self):
        before = game.backup(2), game.backup(2)
        with patch.object(worldzip, 'check', side_effect=ValueError('CRC')), self.assertRaises(ValueError):
            game.backup(2)
        self.assertEqual(set(before), {p.name for p in game.BACKUPS.iterdir()})
