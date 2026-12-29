"""Read-only views of world stats and SkinsRestorer textures for the admin panel."""
import base64
import hashlib
import http.client
import json
import re
import uuid
from datetime import datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

from store import GAME

ZONE = ZoneInfo('Europe/Moscow')
PALETTE = ('#92efb4', '#78dcff', '#bdacff', '#ffd284', '#ff97bc', '#ff9985')
TEXTURE = re.compile(r'(?:https?://textures\.minecraft\.net)?/texture/([a-f0-9]{56,64})')


def color(name, member):
    return member.get('color') or PALETTE[sum(map(ord, name)) % len(PALETTE)]


def player_id(name):
    # Same UUID as Java's UUID.nameUUIDFromBytes for offline profiles.
    raw = hashlib.md5(('OfflinePlayer:' + name).encode(), usedforsecurity=False).digest()
    return str(uuid.UUID(bytes=raw, version=3))


def read(path):
    try:
        value = json.loads(path.read_bytes())
        return value if isinstance(value, dict) else {}
    except (ValueError, OSError):
        return {}


def texture(name, extra):
    skin = extra.get('skin', '')
    slim = extra.get('slim', False)
    if not skin:
        sr = GAME / 'plugins/SkinsRestorer'
        try:
            key = uuid.UUID(read(sr / 'cache' / (name + '.mojangcache'))['uniqueId'])
            value = read(sr / 'skins' / (str(key) + '.playerskin'))['value']
            texture = json.loads(base64.b64decode(value))['textures']['SKIN']
            skin = texture['url']
            slim = texture.get('metadata', {}).get('model') == 'slim'
        except (ValueError, KeyError, TypeError, AttributeError):
            return None
    match = TEXTURE.fullmatch(skin)
    if match:
        return {'hash': match[1], 'slim': slim}


@lru_cache(maxsize=64)
def png(key):
    if not re.fullmatch('[a-f0-9]{56,64}', key):
        raise ValueError()
    conn = http.client.HTTPSConnection('textures.minecraft.net', timeout=5)
    try:
        conn.request('GET', '/texture/' + key)
        resp = conn.getresponse()
        data = resp.read(131073)
        if (resp.status != 200 or len(data) > 131072 or not data.startswith(b'\x89PNG\r\n\x1a\n')
                or int.from_bytes(data[16:20], 'big') != 64 or int.from_bytes(data[20:24], 'big') not in (32, 64)):
            raise ValueError()
        return data
    finally:
        conn.close()


def profile(name, member, skins, live):
    world = GAME / 'world'
    key = player_id(name) + '.json'
    extra = read(world / 'chank4' / key)
    stats = read(world / 'players/stats' / key).get('stats', {})
    custom = stats.get('minecraft:custom', {})
    mined = stats.get('minecraft:mined', {})
    awards = extra.get('awards', {}).copy() if live else {}
    for adv, value in read(world / 'players/advancements' / key).items():
        if not isinstance(value, dict) or ':recipes/' in adv or not value.get('done'):
            continue
        try:
            when = max(value.get('criteria', {}).values())
            awards[adv] = int(datetime.strptime(when, '%Y-%m-%d %H:%M:%S %z').timestamp())
        except (ValueError, TypeError):
            awards[adv] = 0

    def count(field, stat):
        return max(extra.get(field, 0), custom.get('minecraft:' + stat, 0), live.get(field, 0))

    return dict(name=name, color=color(name, member), skin=texture(name, extra) if skins else None,
                since=extra.get('since'), recent=extra.get('recent', []), days=extra.get('days', {}),
                ticks=count('ticks', 'play_time'), mobs=count('mobs', 'mob_kills'),
                deaths=count('deaths', 'deaths'), kills=count('kills', 'player_kills'),
                placed=extra.get('placed', 0), broken=max(extra.get('broken', 0), sum(mined.values())),
                diamonds=max(extra.get('diamonds', 0), mined.get('minecraft:diamond_ore', 0) +
                             mined.get('minecraft:deepslate_diamond_ore', 0)),
                cm=max(extra.get('cm', 0), sum(v for k, v in custom.items() if k.endswith('_one_cm'))),
                awards=sorted(awards.items(), key=lambda pair: pair[1], reverse=True))


def profiles(members, skins, players):
    today = datetime.now(ZONE).date()
    live = {p['name']: p for p in players}
    return {'palette': PALETTE, 'dates': [(today - timedelta(days=i)).isoformat() for i in reversed(range(14))],
            'profiles': [profile(n, m, skins, live.get(n, {})) for n, m in members.items()]}
