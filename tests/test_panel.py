"""Authenticated HTTP smoke tests against a temporary, sleeping world."""
import gzip
from contextlib import closing
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from domains import public_domains
import game
from links import make_link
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
        self.enterContext(patch.dict(main.sessions, {(False, 'test'): time.time()+30}))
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

    def test_static_compression_and_head_preserve_content_policy(self):
        path = game.ROOT / 'page.html'
        original = b'<script>test()</script><main>' + b'Chank 4 ' * 500 + b'</main>'
        path.write_bytes(original)
        main.assets.compressed.cache_clear()
        self.addCleanup(main.assets.compressed.cache_clear)
        with patch.dict(main.assets.paths, {'/':path}):
            for mode, encoding in [('GET','gzip'),('HEAD','gzip'),('GET','gzip;q=0')]:
                with closing(HTTPConnection(self.host, timeout=3)) as connection:
                    connection.request(mode, '/', headers={'Accept-Encoding':encoding})
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.getheader('Content-Security-Policy'), main.assets.policy(original))
                    self.assertEqual(response.getheader('Vary'), 'Accept-Encoding')
                    data = response.read()
                    if encoding == 'gzip':
                        self.assertEqual(response.getheader('Content-Encoding'), 'gzip')
                        self.assertLess(int(response.getheader('Content-Length')), len(original))
                        if mode == 'HEAD':
                            self.assertEqual(data, b'')
                        else:
                            self.assertEqual(gzip.decompress(data), original)
                    else:
                        self.assertIsNone(response.getheader('Content-Encoding'))
                        self.assertEqual(data, original)
        self.assertEqual(main.assets.compressed.cache_info().hits, 1)
        self.request('session')
        self.assertEqual(main.assets.compressed.cache_info().currsize, 1)

    def test_map_access_and_editing(self):
        pin = dict(op='pin', name='Пещера', kind='mine', shared=False, x=-3, z=27)
        self.assertEqual(self.request('map', authenticated=False)[0], 401)
        self.assertEqual(self.request('action', pin, authenticated=False)[0], 401)
        self.assertEqual(self.request('action', pin, origin='http://elsewhere')[0], 403)
        self.assertEqual(self.request('action', pin | {'x': 1.5})[0], 400)
        self.assertEqual(self.request('action', pin)[0], 200)
        data = self.request('session')[1]
        self.assertNotIn('gameAddress', data)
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

    def test_sleeping_motd_rejects_lost_update_from_another_tab(self):
        previous = self.request('session')[1]['motd']
        first = previous | {'sleep': previous['sleep'] | {'text': 'Проснуться'}}
        request = dict(op='motd', config=first, previous=previous)
        self.assertEqual(self.request('action', request)[0], 200)
        self.assertEqual(self.request('session')[1]['motd'], first)
        status, data = self.request('action', request | dict(config=previous))
        self.assertEqual(status, 400)
        self.assertIn('другой вкладке', data['error'])
        self.assertEqual(self.request('session')[1]['motd'], first)
        self.assertEqual(main.game.status(), 'sleep')

    def test_session_can_skip_unused_console_history_and_log(self):
        server = main.game
        server.log.extend(['a']*100)
        server.history.extend([[0, 0, 20, 0]]*80)
        server.cfg['audit'] = [[0,'log']]*50
        for view, expected in [('compact',(0,0,0)), ('console',(100,0,0)),
                               ('home',(20,80,5)), ('moderation',(0,0,50))]:
            route = 'session?view='+view
            self.assertEqual(self.request(route, authenticated=False), (200, None))
            code, data = self.request(route)
            self.assertEqual(code, 200)
            self.assertEqual(tuple(len(data[k]) for k in ('log','history','audit')), expected)
        self.assertEqual(len(self.request('session')[1]['log']), 100)

    def test_switch_prevents_concurrent_panel_writes(self):
        main.game.job = 'switching'
        for op in ('command','password','restore','settings','motd','read','invite','generation'):
            status, result = self.request('action', dict(op=op))
            self.assertEqual(status, 400)
            self.assertIn('версии', result['error'])
        self.assertEqual(self.request('paper', authenticated=False)[0], 401)
        self.assertEqual(self.request('paper')[0], 200)

    def test_editor_verifies_revision_yaml_and_power_state(self):
        path = main.GAME / 'bukkit.yml'
        path.write_text('foo: true\n')
        _, doc = self.request('action', dict(op='read', name=path.name))
        update = dict(op='write', name=path.name, text='foo: false\n', revision=doc['revision'])
        with patch.object(main.game, 'proc', object()):
            self.assertEqual(self.request('action', update)[0], 400)
        for change in (dict(text='key: [broken'), dict(name='../outside'), dict(revision='')):
            self.assertEqual(self.request('action', update | change)[0], 400)
            self.assertFalse(path.with_suffix('.yml.bak').exists())
        self.assertEqual(self.request('action', update)[0], 200)
        self.assertEqual(self.request('action', update)[0], 400)
        self.assertEqual(path.read_text(), 'foo: false\n')
        self.assertEqual(path.with_suffix('.yml.bak').read_text(), 'foo: true\n')

    def test_malformed_action_is_rejected(self):
        for body in [[], 1, 'data', {}, dict(op='command', text={}), dict(op='motd', config={})]:
            self.assertEqual(self.request('action', body)[0], 400)
        with patch.object(main.game, 'status', return_value='online'):
            for command in ('/ ', 'stop', '/chunky pause', 'minimotd reload', '/minecraft:stop'):
                self.assertEqual(self.request('action', dict(op='command', text=command))[0], 400)

    def test_ambiguous_request_headers_are_rejected(self):
        for key, value in [('Content-Length', '2'),('Transfer-Encoding','chunked'),
                           ('Origin','http://'+self.host), ('Host',self.host)]:
            with closing(HTTPConnection(self.host, timeout=3)) as conn:
                conn.putrequest('POST','/api/action')
                conn.putheader('Content-Type','application/json')
                conn.putheader('Origin','http://'+self.host)
                conn.putheader('Content-Length','2')
                conn.putheader('Cookie','chank=test')
                conn.putheader(key, value)
                conn.endheaders(b'{}')
                self.assertIn(conn.getresponse().status, (400,403))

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
        for addon in ('CustomDiscs', 'packetevents'):
            self.assertFalse(saved['addons'][addon]['enabled'])
            self.assertEqual(self.request('action', change | dict(name=addon, enabled=True))[0], 400)
        self.assertEqual(saved['status'], 'sleep')
        self.assertEqual(game.Game().cfg['addons'], {'voicechat': False})
        self.assertEqual(self.request('action', change | dict(enabled=True))[0], 200)
        self.assertTrue(self.request('state')[1]['addons']['packetevents']['enabled'])
        self.assertEqual(self.request('action', change | dict(name='CustomDiscs'))[0], 200)
        self.assertFalse(self.request('state')[1]['addons']['packetevents']['enabled'])

    def music(self, body=None, route='discs', method='GET', **extra):
        headers = {'Origin': 'http://' + self.host, 'Cookie': 'chank=test',
                   'Content-Type': 'audio/mpeg', 'X-Title': '%D0%9C%D0%B8%D1%80', 'X-Artist': 'Chank'}
        conn = HTTPConnection(self.host, timeout=3)
        try:
            conn.request('POST' if body is not None else method, '/api/' + route, body, headers | extra)
            response = conn.getresponse()
            return response.status, response.headers, response.read()
        finally:
            conn.close()

    # Synthetic MPEG-1 Layer III frames at 128 and 160 kbit/s, no recorded audio.
    sample = b'ID3\x04' + bytes(6) + (b'\xff\xfb\x90\x00' + bytes(413) +
                                        b'\xff\xfb\xa0\x00' + bytes(518)) * 600

    def test_disc_library_and_private_range_playback_while_asleep(self):
        self.assertEqual(self.request('discs', authenticated=False)[0], 401)
        self.assertEqual(self.music(b'bad', Cookie='')[0], 401)
        self.assertEqual(self.music(b'bad', Origin='https://elsewhere')[0], 403)
        self.assertEqual(self.music(b'bad', **{'Content-Type': 'text/plain'})[0], 403)
        for data in (b'bad', b'ID3', self.sample[:400], self.sample[:-6]):
            self.assertEqual(self.music(data)[0], 400)
        for title in ('', 'a%0Ab', 'a'*65):
            self.assertEqual(self.music(b'bad', **{'X-Title': title})[0], 400)
        self.assertEqual(self.request('discs'), (200, []))
        status, _, raw = self.music(self.sample)
        self.assertEqual(status, 200)
        track = json.loads(raw)
        self.assertEqual((track['title'], track['artist'], track['seconds']), ('Мир', 'Chank', 31))
        self.assertEqual(self.request('discs'), (200, [track]))
        self.assertEqual(self.music(self.sample)[0], 400)
        route = 'discs/' + track['id']
        self.assertEqual(self.music(route=route, Cookie='')[0], 401)
        self.assertEqual(self.music(route='discs/../../panel.json')[0], 404)
        status, headers, raw = self.music(route=route, Range='bytes=5-14')
        self.assertEqual((status, raw), (206, self.sample[5:15]))
        self.assertEqual(headers['Content-Range'], f'bytes 5-14/{len(self.sample)}')
        self.assertEqual(headers['Content-Type'], 'audio/mpeg')
        self.assertEqual(self.music(route=route, Range='bytes=-8')[2], self.sample[-8:])
        self.assertEqual(self.music(route=route, Range='bytes=999999-')[0], 416)
        self.assertEqual(self.music(route=route, method='HEAD')[2], b'')
        self.assertEqual(self.music(route=route)[2], self.sample)
        self.assertEqual(self.request('discs/give', dict(id=track['id'], name='Alice'))[0], 400)
        self.assertEqual(self.request('state')[1]['status'], 'sleep')
        self.assertEqual(self.request('action', dict(op='removeDisc', id='../panel.json'))[0], 400)
        self.assertEqual(self.request('action', dict(op='removeDisc', id=track['id']))[0], 200)
        self.assertEqual(self.request('discs'), (200, []))
        self.assertEqual(self.music(route=route)[0], 404)

    def test_disc_delivery_waits_for_matching_paper_receipt_without_resending(self):
        from concurrent.futures import ThreadPoolExecutor
        server = main.game
        server.cfg['members']['Alice'] = dict(banned=False, pending=False, muted=False)
        server.proc = object()
        body = dict(id=json.loads(self.music(self.sample)[2])['id'], name='Alice')

        def heartbeat(**extra):
            return server.heartbeat_data(dict(tiles={}, players=[dict(name='Alice')], spawnX=0, spawnZ=0,
                enabledPlugins=dict(voicechat='1', CustomDiscs='1', packetevents='1'), **extra))['delivery']

        self.assertIsNone(heartbeat())
        self.assertEqual(self.request('discs/give', body | dict(name='@a'))[0], 400)
        with ThreadPoolExecutor() as pool:
            for result, expected in [('Нет места', 400), ('ok', 200)]:
                delivery = pool.submit(self.request, 'discs/give', body)
                for _ in range(100):
                    if server.delivery.pending:
                        break
                    time.sleep(.01)
                job = heartbeat()
                self.assertEqual(job['label'], 'Chank — Мир')
                self.assertEqual(job['file'], body['id'] + '.mp3')
                self.assertIsNone(heartbeat(receipt=dict(id='old', result='ok')))
                self.assertFalse(delivery.done())
                self.assertIsNone(heartbeat(receipt=dict(id=job['id'], result=result)))
                self.assertEqual(delivery.result()[0], expected)
                self.assertNotIn('receipt', server.snapshot)

    def test_paintings_validate_pixels_and_survive_sleep(self):
        def upload(image, **headers):
            return self.music(image, 'paintings', **{'Content-Type': 'application/octet-stream', **headers})

        full = bytes([8, 8]) + bytes([247]) * 1048576
        small = bytes([1, 1]) + bytes([4]) * 16384
        self.assertEqual(self.request('paintings', authenticated=False)[0], 401)
        self.assertEqual(upload(small, Cookie='')[0], 401)
        self.assertEqual(upload(small, Origin='https://elsewhere')[0], 403)
        self.assertEqual(upload(small, **{'X-Title': 'a%0Ab'})[0], 400)
        for bad in (small[:-1], small + b'x', small[:-1]+bytes([248]), small[:-1]+bytes([0]),
                    bytes([9, 1])+bytes([4])*9*16384):
            self.assertEqual(upload(bad)[0], 400)
        self.assertEqual(self.request('paintings')[1]['paintings'], [])
        status, _, raw = upload(full)
        self.assertEqual(status, 200)
        picture = json.loads(raw)
        self.assertEqual(picture['title'], 'Мир')
        self.assertEqual(upload(full)[0], 200)
        self.assertEqual(game.Game().paintings.gallery()['paintings'], [picture])
        path = 'paintings/' + picture['id']
        self.assertEqual(self.music(route=path, Cookie='')[0], 401)
        self.assertEqual(self.music(route=path)[2], full)
        self.assertEqual(self.music(route='paintings/../../panel.json')[0], 404)
        self.assertEqual(self.request('paintings/give', dict(id=picture['id'], name='Alice'))[0], 400)
        self.assertEqual(self.request('state')[1]['status'], 'sleep')
        self.assertEqual(self.request('action', dict(op='removePainting', id=picture['id']))[0], 200)
        self.assertEqual(self.music(route=path)[0], 404)

    def test_caimack_is_private_read_only_and_rejects_stale_entries(self):
        library = main.game.caimack
        library.root = game.ROOT / 'caimack'
        self.assertEqual(self.request('caimack'), (200, dict(connected=False, tracks=[])))
        library.root.mkdir()
        source = library.root / 'song.mp3'
        source.write_bytes(self.sample[:427] + self.sample)
        make_link(self, library.root / 'other.mp3', source)
        (library.root / 'skip.txt').write_bytes(b'ignored')
        self.assertEqual(self.request('caimack', authenticated=False)[0], 401)
        with patch('caimack.metadata', return_value=(
                dict(format='MP3', artist='Artist', title='Track'), (b'image', 'image/png'))):
            catalog = self.request('caimack')[1]
            self.assertTrue(catalog['connected'])
            self.assertEqual(len(catalog['tracks']), 1)
            track = catalog['tracks'][0]
            key = track['id']
            self.assertNotIn('path', track)
            self.assertEqual(self.request('caimack/import', track, authenticated=False)[0], 401)
            self.assertEqual(self.request('caimack/import', track | {'id': '../song.mp3'})[0], 400)
            for route in ['caimack/cover/'+key, 'caimack/audio/'+key]:
                self.assertEqual(self.music(route=route, Cookie='')[0], 401)
            self.assertEqual(self.music(route='caimack/cover/'+key)[2], b'image')
            self.assertEqual(self.music(route='caimack/audio/'+key, Range='bytes=0-9')[2], self.sample[:10])
            self.assertEqual(self.request('caimack/import', track)[0], 200)
            self.assertTrue(self.request('caimack/import', track)[1]['existing'])
            self.assertEqual(len(self.request('discs')[1]), 1)
            self.assertEqual(source.read_bytes(), self.sample[:427] + self.sample)
            source.write_bytes(b'changed')
            self.assertEqual(self.request('caimack/import', track)[0], 400)
            self.assertEqual(self.music(route='caimack/audio/'+key)[0], 404)
            source.unlink()
            self.assertEqual(self.request('caimack?refresh=1')[1]['tracks'], [])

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
        make_link(self, game.BACKUPS / 'world-link.zip', path)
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


class DomainTests(unittest.TestCase):
    def test_public_domains_are_optional_and_independent(self):
        self.assertEqual(public_domains({}), (None, None))
        env = dict(PANEL_DOMAIN='admin.eu.example.org', GAME_DOMAIN='play.example.net')
        self.assertEqual(public_domains(env), ('admin.eu.example.org', 'play.example.net'))

    def test_require_complete_dns_names(self):
        for key in ('PANEL_DOMAIN', 'GAME_DOMAIN'):
            for bad in ['', 'https://test.org', 'bad.one:443', 'test.org/path', 'test.hello\n',
                        '*', '_.test', '-name.test', 'a'*64 + '.test', 'bad..test', '127.0.0.1']:
                with self.subTest(key=key, bad=bad), self.assertRaisesRegex(ValueError, key):
                    public_domains(dict(PANEL_DOMAIN='panel.test', GAME_DOMAIN='mc.test') | {key:bad})


class PublicPanelTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.enterContext(patch.object(main, 'ROOT', root))
        self.enterContext(patch.dict(main.sessions, {(False, 'local'): time.time()+30}, clear=True))
        self.enterContext(patch.dict(main.failures, {True: [], False: []}, clear=True))
        from unittest.mock import Mock
        game = Mock()
        game.state.side_effect = dict
        self.enterContext(patch.object(main, 'game', game, create=True))
        self.enterContext(patch.object(main, 'PANEL_DOMAIN', 'admin.example.org'))
        self.enterContext(patch.object(main, 'GAME_DOMAIN', 'play.example.net'))
        from store import digest
        (root/'admin.hash').write_text(digest('test-password'))
        server = main.HttpsPanel(('127.0.0.1', 0), main.Handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        main.serve(server)
        self.port = server.server_port

    def request(self, route, payload=None, **extra):
        headers = {'Content-Type': 'application/json', 'Host': main.PANEL_DOMAIN,
                   'Origin': 'https://' + main.PANEL_DOMAIN, 'X-Forwarded-Proto': 'https'}
        headers.update(extra)
        conn = HTTPConnection('127.0.0.1', self.port, timeout=3)
        try:
            body = json.dumps(payload) if payload is not None else None
            conn.request('POST' if body else 'GET', '/api/' + route, body, headers)
            response = conn.getresponse()
            self.data = json.loads(response.read())
            return response.status, response.getheader('Set-Cookie')
        finally:
            conn.close()

    def test_https_is_bound_to_the_panel(self):
        for headers in [{'Host': 'play.example.net'}, {'X-Forwarded-Proto': 'http'}]:
            self.assertEqual(self.request('session', **headers)[0], 403)
        for origin in ['http://' + main.PANEL_DOMAIN, 'https://play.example.net', 'null']:
            self.assertEqual(self.request('login', {}, Origin=origin)[0], 403)
        for cookie in ('chank=local', '__Host-chank=local'):
            self.assertEqual(self.request('state', Cookie=cookie)[0], 401)

    def test_https_cookie_login_logout(self):
        status, cookie = self.request('login', {'password': 'test-password'})
        self.assertEqual(status, 200)
        for attr in ['__Host-chank=', 'Secure', 'HttpOnly', 'SameSite=Strict', 'Path=/']:
            self.assertIn(attr, cookie)
        self.assertNotIn('Domain=', cookie)
        header = cookie.split(';')[0]
        for route in ['state', 'session']:
            self.assertEqual(self.request(route, Cookie=header)[0], 200)
            self.assertEqual(self.data['gameAddress'], 'play.example.net')
        self.assertEqual(self.request('logout', {}, Cookie=header)[0], 200)
        self.assertEqual(self.request('logout', {}, Cookie=header)[0], 401)

    def test_public_login_limit_does_not_lock_out_lan(self):
        main.failures[True] = [time.time()] * 8
        self.assertEqual(self.request('login', {'password':'wrong'})[0], 429)
        self.assertFalse(main.failures[False])


class LocalControlTests(unittest.TestCase):
    def test_only_local_key_can_change_power_state(self):
        from unittest.mock import Mock
        game = Mock(token='paper')
        self.enterContext(patch.object(main, 'game', game, create=True))
        self.enterContext(patch.object(main, 'local_key', 'private'))
        server = ThreadingHTTPServer(('127.0.0.1', 0), main.Handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        main.serve(server, internal=True)

        def post(path, key):
            conn = HTTPConnection('127.0.0.1', server.server_port, timeout=3)
            try:
                conn.request('POST', path, '{}', {'Authorization':key})
                response = conn.getresponse()
                response.read()
                return response.status
            finally:
                conn.close()

        game.status.return_value = 'off'
        self.assertEqual(post('/wake', 'private'), 400)
        game.status.return_value = 'sleep'
        self.assertEqual(post('/wake', 'paper'), 404)
        self.assertEqual(post('/sleep', 'other'), 403)
        game.start.assert_not_called()
        game.task.assert_not_called()
        self.assertEqual(post('/wake', 'private'), 200)
        game.start.assert_called_once()
        game.status.return_value = 'online'
        self.assertEqual(post('/sleep', 'private'), 200)
        game.task.assert_called_once_with('sleep')
