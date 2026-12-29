"""Authenticated HTTP smoke tests against a temporary, sleeping world."""
import gzip
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import game
import main


class PanelTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for key, path in [('ROOT', root), ('GAME', root/'game'), ('BACKUPS', root/'backups')]:
            self.enterContext(patch.object(game, key, path))
        (root/'game/world').mkdir(parents=True)
        (root/'game/world/level.dat').write_bytes(b'current level')
        self.enterContext(patch.object(main, 'GAME', root/'game'))
        self.enterContext(patch.object(main, 'game', game.Game(), create=True))
        self.enterContext(patch.dict(main.sessions, {'test': time.time()+30}))
        server = ThreadingHTTPServer(('127.0.0.1', 0), main.Handler)
        server.internal = False
        self.host = '127.0.0.1:' + str(server.server_port)
        server.allowed_hosts = (self.host,)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, args=(.02,), daemon=True).start()

    def request(self, route, payload=None, authenticated=True, origin=None):
        headers = {'Content-Type': 'application/json', 'Accept-Encoding': 'gzip',
                   'Origin': origin or 'http://' + self.host}
        if authenticated:
            headers['Cookie'] = 'chank=test'
        conn = HTTPConnection(self.host, timeout=3)
        try:
            body = json.dumps(payload).encode() if payload is not None else None
            conn.request('POST' if body else 'GET', '/api/' + route, body, headers)
            response = conn.getresponse()
            raw = response.read()
            if response.getheader('Content-Encoding') == 'gzip':
                raw = gzip.decompress(raw)
            return response.status, json.loads(raw)
        finally:
            conn.close()

    def test_map_access_and_editing(self):
        pin = dict(op='pin', name='Пещера', kind='mine', shared=False, x=-3, z=27)
        self.assertEqual(self.request('map', authenticated=False)[0], 401)
        self.assertEqual(self.request('action', pin, authenticated=False)[0], 401)
        self.assertEqual(self.request('action', pin, origin='http://elsewhere')[0], 403)
        self.assertEqual(self.request('action', pin | {'x': 1.5})[0], 400)
        self.assertEqual(self.request('action', pin)[0], 200)
        data = self.request('session')[1]
        key = data['atlas']['pins'][0]['id']
        self.assertEqual(self.request('action', pin | dict(id=key, shared=True))[0], 200)
        self.assertTrue(self.request('state')[1]['atlas']['pins'][0]['shared'])
        self.assertEqual(self.request('action', dict(op='unpin', id=key))[0], 200)
        self.assertFalse(self.request('state')[1]['atlas']['pins'])
        tiles = {f'{i},0': 'g'*16 + chr(382)*16 for i in range(120)}
        main.game.atlas.update(tiles, dict(x=0,z=0))
        self.assertEqual(self.request('map'), (200, tiles))

    def test_verification_is_protected_and_read_only(self):
        archive = game.backup(5)
        body = dict(name=archive)
        self.assertEqual(self.request('verify', body, authenticated=False)[0], 401)
        self.assertEqual(self.request('verify', body, origin='http://elsewhere')[0], 403)
        self.assertEqual(self.request('verify', dict(name='../bad'))[0], 400)
        status, report = self.request('verify', body)
        self.assertEqual((status, report['files']), (200, 1))
        self.assertEqual(self.request('state')[1]['status'], 'sleep')

    def test_addon_api_only_accepts_pinned_names_and_booleans(self):
        change = dict(op='addon', name='voicechat', enabled=False)
        self.assertEqual(self.request('action', change, authenticated=False)[0], 401)
        self.assertEqual(self.request('action', change, origin='http://elsewhere')[0], 403)
        for invalid in [dict(name='../Chank'), dict(name='Chank'), dict(enabled=1), dict(enabled='true')]:
            self.assertEqual(self.request('action', change | invalid)[0], 400)
        self.assertTrue(self.request('state')[1]['addons']['voicechat']['enabled'])
        self.assertEqual(self.request('action', change)[0], 200)
        saved = self.request('state')[1]
        self.assertFalse(saved['addons']['voicechat']['enabled'])
        self.assertIsNone(saved['addons']['voicechat']['launched'])
        self.assertTrue(saved['addons']['GSit']['enabled'])
        self.assertEqual(saved['status'], 'sleep')
        self.assertEqual(game.Game().cfg['addons'], {'voicechat': False})

    def test_world_rules_require_login_and_never_wake_paper(self):
        self.assertEqual(self.request('rules', authenticated=False)[0], 401)
        body = dict(op='rules', world='overworld', changes=dict(pvp=dict(before=True, after=False)))
        self.assertEqual(self.request('action', body, authenticated=False)[0], 401)
        self.assertEqual(self.request('action', body, origin='http://elsewhere')[0], 403)
        self.assertEqual(self.request('action', body)[0], 400)
        status, data = self.request('rules')
        self.assertEqual(status, 200)
        self.assertEqual(data['worlds'], {})
        state = self.request('state')[1]
        self.assertEqual(data['revision'], state['rulesRevision'])
        self.assertEqual(state['status'], 'sleep')
        self.assertNotIn('pvp', state)
        self.assertNotIn('catalog', state)

    def test_command_catalog_is_private_and_never_starts_paper(self):
        self.assertEqual(self.request('completions', authenticated=False)[0], 401)
        self.assertEqual(self.request('state')[1]['commandRevision'], '')
        path = main.game.catalog
        path.parent.mkdir(parents=True)
        for broken in [None, '{', '[]', '{"nodes":[{"name":"","next":[2]}]}']:
            if broken is not None:
                path.write_text(broken)
            status, data = self.request('completions')
            self.assertEqual(status, 200)
            self.assertNotIn('nodes', data)
            self.assertEqual(data['rules']['keep_inventory'][1], False)
        nodes = [dict(name='', next=[1]), dict(name='execute', redirect=0)]
        path.write_text(json.dumps(dict(nodes=nodes, items=['diamond'])))
        status, data = self.request('completions')
        self.assertEqual(status, 200)
        self.assertEqual(data['nodes'], nodes)
        self.assertEqual(data['items'], ['diamond'])
        state = self.request('session')[1]
        self.assertEqual(state['commandRevision'], str(path.stat().st_mtime_ns))
        self.assertNotIn('nodes', state)
        self.assertEqual(state['status'], 'sleep')

    def test_bookmarks_and_downloads_require_session_and_known_archive(self):
        name = game.backup(5)
        path = game.BACKUPS / name
        (game.BACKUPS / 'world-link.zip').symlink_to(path)
        body = dict(op='bookmark', name=name, title='До стройки')
        self.assertEqual(self.request('action', body, authenticated=False)[0], 401)
        self.assertEqual(self.request('action', body, origin='http://elsewhere')[0], 403)
        for title in [False, 'x'*61, 'a\nb']:
            self.assertEqual(self.request('action', body | dict(title=title))[0], 400)
        for wrong in ['../panel.json', 'world-link.zip', '../backups/'+name, '%2e%2e%2fpanel.json']:
            self.assertEqual(self.request('action', body | dict(name=wrong))[0], 400)
            self.assertEqual(self.request('backups/'+wrong)[0], 404)
        self.assertEqual(self.request('action', body)[0], 200)
        self.assertEqual(self.request('session')[1]['savedBackups'][name], 'До стройки')
        self.assertEqual(self.request('backups/'+name, authenticated=False)[0], 401)
        for method in ('GET','HEAD'):
            conn = HTTPConnection(self.host, timeout=3)
            try:
                conn.request(method, '/api/backups/'+name, headers={'Cookie':'chank=test'})
                response = conn.getresponse()
                self.assertEqual(response.status, 200)
                self.assertEqual(response.getheader('Content-Type'), 'application/zip')
                self.assertIn(name, response.getheader('Content-Disposition'))
                self.assertIn('no-store', response.getheader('Cache-Control'))
                self.assertEqual(int(response.getheader('Content-Length')), path.stat().st_size)
                self.assertEqual(response.read(), path.read_bytes() if method=='GET' else b'')
            finally:
                conn.close()
        self.assertEqual(self.request('state')[1]['status'], 'sleep')

    def test_scheduling_never_wakes_paper(self):
        body = dict(op='schedule', action='restart', delay=60)
        self.assertEqual(self.request('action', body, authenticated=False)[0], 401)
        self.assertEqual(self.request('action', body, origin='http://elsewhere')[0], 403)
        self.assertEqual(self.request('action', body)[0], 400)
        self.assertEqual(self.request('action',dict(op='cancel', id='old'))[0], 400)
        state = self.request('session')[1]
        self.assertIsNone(state['plan'])
        self.assertEqual(state['status'], 'sleep')
