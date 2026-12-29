import base64
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import profiles
import proxy


class ProfilesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(patch.object(profiles, 'GAME', self.root))
        self.key = profiles.player_id('Stage26') + '.json'

    def save(self, kind, value):
        path = self.root / 'world' / kind / self.key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value))

    def test_stats(self):
        self.assertEqual(self.key, '466d5dea-50da-386c-b4cf-e7d6a3508290.json')
        self.save('players/stats', {'stats': {
            'minecraft:custom': {'minecraft:play_time': 2500, 'minecraft:walk_one_cm': 127,
                                 'minecraft:swim_one_cm': 13, 'minecraft:jump': 7},
            'minecraft:mined': {'minecraft:diamond_ore': 2, 'minecraft:deepslate_diamond_ore': 3,
                                'minecraft:stone': 77}}})
        self.save('players/advancements', {
            'minecraft:recipes/x': {'done': True},
            'minecraft:adventure/root': {'done': False},
            'minecraft:story/mine_stone': {'done': True, 'criteria': {'a': '2026-12-29 02:47:27 +0300'}},
            'DataVersion': 5023})
        self.save('chank4', {'ticks': 2700, 'placed': 14, 'broken': 45, 'mobs': 5, 'diamonds': 4,
                             'awards': {'minecraft:story/mine_stone': 123}})
        data = profiles.profiles({'Stage26': {'hash': 'private'}}, False, [{'name': 'Stage26', 'deaths': 3}])
        p = data['profiles'][0]
        self.assertEqual(len(data['dates']), 14)
        self.assertNotIn('private', str(p))
        self.assertEqual((p['ticks'], p['cm'], p['broken'], p['diamonds']), (2700, 140, 82, 5))
        self.assertEqual((p['placed'], p['mobs'], p['deaths']), (14, 5, 3))
        self.assertEqual(p['awards'], [('minecraft:story/mine_stone', 1798501647)])

    def test_new_and_missing(self):
        p = profiles.profile('Stage26', {}, True, {})
        self.assertIsNone(p['skin'])
        self.assertIsNone(p['since'])
        self.assertEqual(p['awards'], [])
        self.assertEqual(p['ticks'], 0)
        self.assertIn(p['color'], profiles.PALETTE)

    def test_texture_path(self):
        key = 'b' * 64
        skin = {'skin': '/texture/' + key, 'slim': True}
        self.assertEqual(profiles.texture('Stage26', skin), {'hash': key, 'slim': True})
        for path in ('https://example.org/texture/' + key, '/texture/../x', '/texture/' + key + '?extra'):
            self.assertIsNone(profiles.texture('Stage26', {'skin': path}))

    def test_sleep_listing(self):
        data = proxy.listing('sleep', 0)
        self.assertEqual(data['players'], {'online': 0, 'max': 10})
        icon = base64.b64decode(data['favicon'].split(',')[1])
        self.assertEqual(icon[16:24], b'\x00\x00\x00@' * 2)
        self.assertIn('Спит', str(data['description']))
