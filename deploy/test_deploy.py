"""Deployment checks without starting containers or contacting a router."""
import json
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from deploy import ports


class DeploymentTests(unittest.TestCase):
    def config(self, **settings):
        raw = subprocess.check_output(
            ['docker', 'compose', '--env-file', '.env.example', 'config', '--format', 'json'],
            cwd=Path(__file__).resolve().parents[1],
            env={**{k: v for k, v in os.environ.items()
                    if not k.startswith(('COMPOSE_', 'CHANK_', 'LAN_', 'CAIMACK_'))
                    and k not in ('PANEL_DOMAIN', 'GAME_DOMAIN', 'GAME_BIND')},
                 'COMPOSE_PATH_SEPARATOR': ':', **settings})
        return json.loads(raw)

    def test_new_install_is_local(self):
        server = self.config()['services']['server']
        self.assertNotIn('PANEL_DOMAIN', server['environment'])
        self.assertEqual({p['host_ip'] for p in server['ports']}, {'127.0.0.1'})

    def test_lab_never_inherits_production_volumes_ports_or_eula(self):
        config = self.config(COMPOSE_FILE='compose.test.yaml', EULA='true')
        self.assertEqual(config['name'], 'chank4-lab')
        server = config['services']['server']
        self.assertEqual(server['environment']['EULA'], 'false')
        self.assertEqual({p['host_ip'] for p in server['ports']}, {'127.0.0.1'})
        self.assertEqual({str(p['published']) for p in server['ports']}, {'28414','35565','34454'})
        self.assertTrue(server['read_only'])
        self.assertEqual(len(server['volumes']), 1)
        mount, = server['volumes']
        self.assertEqual((mount['target'], mount['type'], mount['source']), ('/state','volume','sandbox'))

    def test_caimack_mount_is_optional_and_read_only(self):
        volumes = self.config()['services']['server']['volumes']
        self.assertNotIn('/caimack', [v['target'] for v in volumes])
        config = self.config(COMPOSE_FILE='compose.yaml:compose.caimack.yaml', CAIMACK_MUSIC='/music')
        mount = next(v for v in config['services']['server']['volumes'] if v['target'] == '/caimack')
        self.assertEqual(mount['source'], '/music')
        self.assertTrue(mount['read_only'])
        self.assertFalse(mount['bind'].get('create_host_path', False))

    def test_lan_bindings_follow_ip(self):
        config = self.config(COMPOSE_FILE='compose.yaml:compose.lan.yaml',
                             LAN_IP='10.1.2.3', LAN_PREFIX='26')
        server = config['services']['server']
        self.assertEqual(server['environment']['LAN_ADDRESS'], '10.1.2.3/26')
        self.assertEqual({p['host_ip'] for p in server['ports']}, {'127.0.0.1', '10.1.2.3'})
        self.assertNotIn('GAME_DOMAIN', server['environment'])

    def test_standalone_and_shared_gateway(self):
        for standalone in [True, False]:
            files = 'compose.yaml:compose.public.yaml' + (':compose.caddy.yaml' if standalone else '')
            config = self.config(COMPOSE_FILE=files, LAN_IP='10.1.2.3',
                                 PANEL_DOMAIN='admin.example.org', GAME_DOMAIN='play.example.net')
            server = config['services']['server']
            self.assertEqual(server['environment']['PANEL_DOMAIN'], 'admin.example.org')
            self.assertEqual(server['environment']['GAME_DOMAIN'], 'play.example.net')
            self.assertNotIn(8416, {p['target'] for p in server['ports']})
            if standalone:
                self.assertEqual(config['services']['caddy']['environment']['PANEL_DOMAIN'],
                                 'admin.example.org')
                self.assertTrue(config['networks']['web']['internal'])
            else:
                self.assertTrue(config['networks']['web']['external'])

    def test_upnp_never_replaces_existing_mapping(self):
        other = dict(NewInternalClient='10.1.2.9', NewInternalPort='25565', NewEnabled='1')
        with patch.object(ports, 'call', return_value=other) as request, patch('builtins.print'):
            self.assertFalse(ports.check('10.1.2.3', None, 'TCP', 25565, 'Test', True))
            request.assert_called_once()
            self.assertEqual(request.call_args.args[2], 'GetSpecificPortMappingEntry')
