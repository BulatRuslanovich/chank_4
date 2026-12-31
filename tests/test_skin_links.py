"""Exercise the launcher endpoint and the Paper heartbeat without sending a real skin."""
from http.client import HTTPConnection
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import game
import main

HOST = 'panel.example.org'
TOKEN = 'a' * 32
SKIN = {'player': 'Pine', 'model': 'slim', 'skin': 'f' * 32}


class LinkTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root/'game/world').mkdir(parents=True)
        for key, path in [('ROOT', root), ('GAME', root/'game'), ('BACKUPS', root/'backups')]:
            self.enterContext(patch.object(game, key, path))
        self.game = game.Game()
        self.enterContext(patch.object(main, 'game', self.game, create=True))
        self.enterContext(patch.object(main, 'PANEL_DOMAIN', HOST))
        self.game.proc = object()
        self.game.cfg['members'] = {name: dict(banned=False, pending=False, muted=False) for name in ['Pine', 'Elm']}
        self.server = main.HttpsPanel(('127.0.0.1', 0), main.Handler)
        self.server.internal = False
        self.server.allowed_hosts = (HOST,)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True).start()
        self.heartbeat()

    def heartbeat(self, token=TOKEN):
        return self.game.heartbeat_data(dict(players=[{'name':'Pine'}, {'name':'Elm'}],
                                        enabledPlugins={'SkinsRestorer':'15'}, spawnX=0, spawnZ=0, tiles={},
                                        skinRequests={'Pine':token} if token else {}))['skinLinks']

    def post(self, payload=SKIN, token=TOKEN, **extra):
        headers = {'Host':HOST, 'Origin':'https://'+HOST, 'X-Forwarded-Proto':'https',
                   'Content-Type':'application/json', 'Authorization':'Bearer '+token}
        conn = HTTPConnection('127.0.0.1', self.server.server_port, timeout=2)
        try:
            conn.request('POST','/api/lolymc/skin',json.dumps(payload),headers | extra)
            resp = conn.getresponse()
            resp.read()
            return resp.status
        finally:
            conn.close()

    def test_scoped_one_shot(self):
        self.assertNotIn(TOKEN, str(self.game.snapshot))
        self.assertEqual(self.heartbeat(), {TOKEN:{}})
        self.assertEqual(self.post(token='b'*32),403)
        self.assertEqual(self.post(Cookie='chank=unused'),403)
        self.assertEqual(self.post(Origin='https://other.invalid'),403)
        for diff in [dict(player='Elm'),dict(model='slim other'),dict(skin='https://other.invalid'),
                     dict(skin='e'*32+'\n'),dict(cmd='stop')]:
            self.assertEqual(self.post(SKIN | diff),403)
        self.assertEqual(self.post(),202)
        self.assertEqual(self.post(),403)
        self.assertEqual(self.heartbeat(), {TOKEN:{'model':'slim','skin':'f'*32}})
        self.assertEqual(self.heartbeat(None), {})
        self.assertEqual(self.post(),403)

    def test_reissue_timeout_and_revocation(self):
        self.game.skin_links.links['Pine'].expires = time.monotonic() - 1
        self.assertEqual(self.post(),403)
        self.assertEqual(self.heartbeat(),{})
        other = 'b'*32
        self.heartbeat(other)
        self.assertEqual(self.post(),403)
        self.assertEqual(self.post(token=other),202)
        self.game.cfg['members']['Pine']['banned'] = True
        self.assertEqual(self.heartbeat(other),{})
        self.assertEqual(self.post(token=other),403)

    def test_cannot_queue_when_offline_or_disabled(self):
        self.game.heartbeat = 0
        self.assertEqual(self.post(),403)
        self.game.cfg['skins'] = False
        self.assertEqual(self.heartbeat(),{})
        self.assertEqual(self.post(),403)
