import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import game
from store import Store


class ChankTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = Store(self.root / 'players.json')
        for k, p in [('ROOT', self.root), ('GAME', self.root/'game'), ('BACKUPS', self.root/'backups')]:
            self.enterContext(patch.object(game, k, p))
        game.BACKUPS.mkdir()
        (game.GAME/'world').mkdir(parents=True)
        self.level = game.GAME/'world/level.dat'
        self.level.write_bytes(b'original')

    def test_auth(self):
        code = self.db.change('invite', 'Alice')['code']
        self.assertNotIn(code, self.db.path.read_text())
        self.assertNotIn('hash', json.dumps(self.db.public()))
        self.assertFalse(self.db.allowed('alice'))
        with self.assertRaises(ValueError):
            self.db.change('invite', 'alice')
        self.assertFalse(self.db.authenticate('Alice', 'testpass', 'wrong'))
        self.assertTrue(self.db.authenticate('Alice', 'testpass', code))
        self.assertFalse(self.db.authenticate('Alice', 'newpass1', code))
        self.assertTrue(self.db.authenticate('Alice', 'testpass', ''))
        self.db.change('ban', 'Alice')
        self.assertFalse(self.db.authenticate('Alice', 'testpass', ''))
        self.db.change('unban', 'Alice')
        self.db.change('reset', 'Alice')
        self.assertFalse(self.db.authenticate('Alice', 'testpass', ''))
        self.db.member('Alice')['expires'] = time.time() - 1
        self.assertFalse(self.db.allowed('Alice'))
        self.db.change('remove','Alice')
        self.assertFalse(self.db.allowed('Alice'))

    def test_restore(self):
        name = game.backup(5)
        self.level.write_bytes(b'changed')
        game.restore(name, 5)
        self.assertEqual(self.level.read_bytes(), b'original')
        self.assertEqual(len(game.archives()), 2)
        for _ in range(4):
            game.backup(3)
        self.assertEqual(len(game.archives()), 3)

    def test_reject_bad_zip(self):
        with ZipFile(game.BACKUPS/'world-bad.zip','w') as z:
            z.writestr('world/level.dat', b'bad')
            z.writestr('world/../other', b'bad')
        with self.assertRaises(ValueError):
            game.restore('world-bad.zip',5)
        self.assertEqual(self.level.read_bytes(),b'original')

    def test_dimension_and_player_layout(self):
        names = ['dimensions/minecraft/'+d+'/region/r.0.0.mca'
                 for d in ('overworld', 'the_nether', 'the_end')] + ['players/data/test.dat']
        for n in names:
            p = game.GAME/'world'/n
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(n)
        name = game.backup(5)
        for n in names:
            (game.GAME/'world'/n).unlink()
        game.restore(name,5)
        for n in names:
            self.assertEqual((game.GAME/'world'/n).read_text(),n)

    def test_release(self):
        from proxy import GAME_VERSION, PROTOCOL, integer, number
        from io import BytesIO
        root = Path(__file__).resolve().parents[1]
        self.assertIn(f"VERSION = '{GAME_VERSION}'", (root/'fetch.py').read_text())
        self.assertIn(f"api-version: '{GAME_VERSION}'",
                      (root/'plugin/src/main/resources/plugin.yml').read_text())
        self.assertEqual(integer(BytesIO(number(PROTOCOL))), 777)

    def test_lan_access(self):
        import lan
        from ipaddress import IPv4Interface
        with patch.object(lan, 'LAN', IPv4Interface('192.168.1.50/24')):
            self.assertTrue(lan.allowed('192.168.1.12'))
            for source in ('127.0.0.1', '172.22.0.1', '100.98.69.113', '192.168.0.12', '203.0.113.8'):
                self.assertFalse(lan.allowed(source))
                for service in (lan.LanProxy,lan.LanPanel):
                    self.assertFalse(service.verify_request(object(), None, (source, 1234)))
        with patch.object(lan, 'LAN', None):
            self.assertFalse(lan.allowed('192.168.1.12'))

    def test_ui_routes_and_script_policy(self):
        import assets
        web = self.root / 'web'
        (web/'players').mkdir(parents=True)
        (web/'players/index.html').write_bytes(b'<script>abc</script>')
        (web/'players/index.txt').write_text('flight')
        (web/'unsafe').symlink_to(self.level)
        with patch.object(assets, 'paths', assets.build_index(web)):
            for route in ('/players', '/players/', '/players/index.html'):
                asset = assets.lookup(route)
                self.assertIn("script-src 'self' 'sha256-ungWv48Bz+pBQUDeXa4iI7ADYaOWF3qctBD/YfIAFa0='", asset['csp'])
            self.assertEqual(assets.lookup('/players/index.txt?_rsc=1')['mime'], 'text/x-component')
            for invalid in ('/unsafe','/../admin.hash','/%2e%2e/game/world/level.dat','/api/state'):
                self.assertIsNone(assets.lookup(invalid))
