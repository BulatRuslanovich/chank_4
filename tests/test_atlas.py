import gzip
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import zlib

import atlas
import game
from paper_fixtures import distribution, level


class AtlasTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.world = self.root / 'game/world'
        self.world.mkdir(parents=True)
        for key, path in [('ROOT', self.root), ('GAME', self.world.parent), ('BACKUPS', self.root/'backups')]:
            self.enterContext(patch.object(game, key, path))
        self.pin = dict(op='pin', name='  Мост  ', x=-27, z=39, kind='flag', shared=False)

    def test_import_only_known_tiles(self):
        spawn = b'\x0a\x00\x05spawn\x0b\x00\x03pos\x00\x00\x00\x03' + struct.pack('>iii', -11, 68, 0)
        (self.world/'level.dat').write_bytes(gzip.compress(spawn+b'minecraft:overworld'))
        legacy = self.root / 'map.json'
        legacy.write_text(json.dumps({'-1,-1': 'g'*16, '0,0': 's'*16, 'bad': 'g'*16}))
        folder = self.world / 'dimensions/minecraft/overworld/region'
        folder.mkdir(parents=True)
        words = [0]*37
        for i in range(256):
            words[i//7] |= (i+65) << (9*(i % 7))
        raw = (b'\x0a\x00\x0aHeightmaps\x0c\x00\x0dWORLD_SURFACE\x00\x00\x00\x25'
               + struct.pack('>37Q', *words))
        compressed = zlib.compress(raw)
        region = bytearray(8192)
        struct.pack_into('>I', region, 4092, 2*256 + 1)
        region += struct.pack('>IB', len(compressed)+1, 2) + compressed
        (folder/'r.-1.-1.mca').write_bytes(region)
        a = atlas.Atlas(self.world, legacy)
        self.assertEqual(a.spawn, {'x': -11, 'z': 0})
        self.assertEqual(len(a.tiles), 2)
        self.assertEqual(a.tiles['0,0'], 's'*16)
        self.assertEqual([ord(h)-320 for h in a.tiles['-1,-1'][16:]],
                         [16*z+x for z in range(2, 16, 4) for x in range(2, 16, 4)])
        self.assertTrue(legacy.with_suffix('.legacy.json').exists())
        self.assertEqual(a.tiles, atlas.Atlas(self.world, legacy).tiles)
        self.assertEqual(len(list(folder.iterdir())), 1)

    def test_heartbeat_private_by_default_and_stable_revision(self):
        server = game.Game()
        def heartbeat(tile):
            return server.heartbeat_data(dict(tiles={'0,0': tile}, spawnX=4, spawnZ=-1, players=[]))
        t = 'w'*16 + chr(382)*16
        server.atlas.change(self.pin)
        self.assertEqual(heartbeat(t)['pins'], [])
        current = server.atlas.revision
        key = next(iter(server.atlas.pins))
        self.assertEqual(server.atlas.pins[key]['name'], 'Мост')
        server.atlas.change(self.pin | dict(id=key, shared=True))
        self.assertEqual(heartbeat(t)['pins'][0]['id'], key)
        self.assertEqual(server.atlas.revision, current)
        heartbeat(t.replace('w', 's'))
        self.assertNotEqual(server.atlas.revision, current)
        server.atlas.change(dict(op='unpin', id=key))
        self.assertFalse(heartbeat(t)['pins'])
        self.assertEqual(atlas.Atlas(self.world).pins, {})
        with self.assertRaises(ValueError):
            server.atlas.change(self.pin | dict(id=key))

    def test_markers_are_bounded_and_atomic(self):
        a = atlas.Atlas(self.world)
        for bad in (dict(x=True), dict(z=3.1), dict(x=30000000), dict(shared='false'),
                    dict(kind='invalid'), dict(name='  '), dict(name='x'*33), dict(name='a\nb')):
            with self.assertRaises(ValueError):
                a.change(self.pin | bad)
        with patch.object(atlas, 'write', side_effect=OSError('full')), self.assertRaises(OSError):
            a.change(self.pin)
        self.assertFalse(a.pins)
        with patch.object(atlas, 'LIMIT', 1):
            a.change(self.pin)
            with self.assertRaises(ValueError):
                a.change(self.pin)
        self.assertEqual(a.pins, atlas.Atlas(self.world).pins)

    def test_restoring_replaces_pins_and_surface(self):
        (self.world/'level.dat').write_bytes(level())
        server = game.Game()
        server.paper.selected, _ = distribution()
        server.atlas.update({'-2,1': 'f'*16}, {'x': 2, 'z': 0})
        server.atlas.change(self.pin)
        archive = game.backup(5)
        self.assertTrue(server.inspect(archive)['atlas'])
        server.atlas.change(self.pin | dict(shared=True))
        server.atlas.update({'0,0': 'g'*16}, {'x': 3, 'z': 2})
        server.atlas.save()
        rev = server.atlas.revision
        server.operate('restore', archive)
        self.assertFalse(server.fault)
        self.assertEqual(len(server.atlas.pins), 1)
        self.assertEqual(server.atlas.tiles, {'-2,1': 'f'*16})
        self.assertNotEqual(rev, server.atlas.revision)

    def test_broken_atlas_is_preserved(self):
        path = self.world / 'chank4/atlas.json'
        path.parent.mkdir()
        path.write_text('{broken')
        with patch('builtins.print'):
            a = atlas.Atlas(self.world)
        self.assertTrue(a.error)
        with self.assertRaises(ValueError):
            a.change(self.pin)
        self.assertEqual(path.read_text(), '{broken')
