"""Verify the plugin allowlist, first-run presets and UDP return paths without Paper."""
from pathlib import Path
import socket
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import addons
import voice
from links import make_link


class AddonTests(unittest.TestCase):
    def test_reuse_identical_jars_and_replace_modified_bytes_without_following_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, dest = root / 'source.jar', root / 'live.jar'
            source.write_bytes(b'plugin')
            old = root / 'unrelated'
            old.write_bytes(b'preserve this')
            make_link(self, root / 'live.jar.new', old)
            addons.copy(source, dest)
            self.assertEqual(old.read_bytes(), b'preserve this')
            with patch('addons.tempfile.NamedTemporaryFile', side_effect=AssertionError):
                addons.copy(source, dest)
            dest.write_bytes(b'broken')
            addons.copy(source, dest)
            self.assertEqual(dest.read_bytes(), b'plugin')
            with self.assertRaisesRegex(ValueError, 'ссылка'):
                addons.directory(root, 'live.jar.new')

    def test_copy_failure_preserves_working_jar(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, dest = root / 'source.jar', root / 'live.jar'
            source.write_bytes(b'new')
            dest.write_bytes(b'original')
            with patch('addons.shutil.copyfileobj', side_effect=OSError), self.assertRaises(OSError):
                addons.copy(source, dest)
            self.assertEqual(dest.read_bytes(), b'original')
            self.assertEqual(set(root.iterdir()), {source, dest})

    def test_only_manage_bundled_jars_and_preserve_edited_presets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plugins = root / 'plugins'
            plugins.mkdir()
            (plugins/'personal.jar').write_bytes(b'other')
            bundle = root / 'addons'
            (bundle/'voicechat').mkdir(parents=True)
            (bundle/'voicechat/voicechat-server.properties').write_text('port=24454')
            for name in addons.CATALOG:
                (bundle/(name+'.jar')).write_bytes(name.encode())
            with patch.object(addons, 'BUNDLE', bundle):
                all_on = addons.selection({})
                self.assertTrue(all(all_on.values()))
                addons.install(plugins, all_on)
                preset = plugins/'voicechat/voicechat-server.properties'
                self.assertEqual(preset.read_text(), 'port=24454')
                preset.write_text('custom')
                jar = plugins/'Chank4-voicechat.jar'
                self.assertEqual(jar.read_bytes(), b'voicechat')
                addons.install(plugins, all_on | {'voicechat': False})
                self.assertFalse(jar.exists())
                self.assertTrue((plugins/'Chank4-GSit.jar').exists())
                addons.install(plugins, all_on)
                self.assertTrue(jar.exists())
                self.assertEqual(preset.read_text(), 'custom')
                self.assertEqual((plugins/'personal.jar').read_bytes(), b'other')


class VoiceTests(unittest.TestCase):
    def endpoint(self):
        sock = self.enterContext(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
        sock.bind(('127.0.0.1', 0))
        sock.settimeout(.75)
        return sock

    def setUp(self):
        self.upstream = self.endpoint()
        self.alice, self.bob = self.endpoint(), self.endpoint()
        self.listening = voice.listener(0)
        self.dest = ('127.0.0.1', self.listening.getsockname()[1])
        self.allowed = self.live = True
        self.done = threading.Event()
        self.worker = threading.Thread(target=voice.relay, daemon=True, args=(
            {self.listening: lambda ip: self.allowed}, lambda: self.live, self.done,
            self.upstream.getsockname()))
        self.worker.start()

    def tearDown(self):
        self.done.set()
        self.alice.sendto(b'', self.dest)
        self.worker.join(2)
        self.assertFalse(self.worker.is_alive())

    def test_independent_clients(self):
        self.alice.sendto(b'A', self.dest)
        self.bob.sendto(b'B', self.dest)
        routes = dict(self.upstream.recvfrom(100) for _ in range(2))
        self.assertNotEqual(routes[b'A'], routes[b'B'])
        for name in (b'B', b'A'):
            self.upstream.sendto(name, routes[name])
        self.assertEqual(self.alice.recvfrom(100), (b'A', self.dest))
        self.assertEqual(self.bob.recvfrom(100), (b'B', self.dest))

    def test_filter_and_sleep(self):
        self.upstream.settimeout(.12)
        for self.allowed, self.live in [(False, True), (True, False)]:
            self.alice.sendto(b'ignored', self.dest)
            with self.assertRaises(TimeoutError):
                self.upstream.recvfrom(100)

    def test_bound_and_reclaim_inactive_clients(self):
        with patch.object(voice, 'LIMIT', 1), patch.object(voice, 'IDLE', .25):
            self.alice.sendto(b'first', self.dest)
            self.assertEqual(self.upstream.recv(100), b'first')
            self.bob.sendto(b'full', self.dest)
            self.upstream.settimeout(.1)
            with self.assertRaises(TimeoutError):
                self.upstream.recv(100)
            time.sleep(.2)
            self.bob.sendto(b'', self.dest)  # wake the idle sweep
            self.bob.sendto(b'new', self.dest)
            self.upstream.settimeout(.75)
            self.assertEqual(self.upstream.recv(100), b'new')
