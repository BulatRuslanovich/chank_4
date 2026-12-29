"""Overworld atlas. Only sample chunks that Paper has already visited."""
import gzip
import json
import re
import secrets
import struct
import time
import zlib

from store import write

KINDS = ('home', 'mine', 'portal', 'farm', 'village', 'flag')
LIMIT = 48
BORDER = 29_999_984
TILE = re.compile(r'[gwsfrli]{16}(?:[\u0100-\u027f]{16})?')
COORDS = re.compile(r'-?\d{1,7},-?\d{1,7}')


def point(x, z):
    if any(type(n) is not int or abs(n) > BORDER for n in (x, z)):
        raise ValueError('Укажи целые координаты в пределах мира')
    return dict(x=x, z=z)


def marker(data, key):
    name = data['name'].strip()
    if not name.isprintable() or not 1 <= len(name) <= 32:
        raise ValueError('Название должно содержать от 1 до 32 видимых знаков')
    if data['kind'] not in KINDS or type(data['shared']) is not bool:
        raise ValueError('Проверь тип и видимость метки')
    return dict(id=key, name=name, kind=data['kind'], shared=data['shared'],
                **point(data['x'], data['z']))


def saved_spawn(world):
    # The 26.3 level.dat stores spawn.pos as a three-element TAG_Int_Array.
    try:
        with gzip.open(world / 'level.dat') as level:
            data = level.read(2**20)
        tag = b'\x0a\x00\x05spawn\x0b\x00\x03pos\x00\x00\x00\x03'
        offset = data.index(tag) + len(tag)
        x, _, z = struct.unpack_from('>iii', data, offset)
        if b'minecraft:overworld' in data[offset:offset+80]:
            return point(x, z)
    except (OSError, EOFError, ValueError, struct.error, zlib.error):
        pass
    return None


def saved_heights(stream, x, z):
    """Cold upgrade of the old 4×4 colour samples, specific to 26.3 overworld regions."""
    stream.seek(4 * ((x & 31) + 32 * (z & 31)))
    slot, = struct.unpack('>I', stream.read(4))
    if slot >> 8 < 2:
        return ''
    stream.seek((slot >> 8) * 4096)
    size, codec = struct.unpack('>IB', stream.read(5))
    if codec != 2 or not 1 < size <= (slot & 255) * 4096 - 4:
        return ''
    inflater = zlib.decompressobj()
    raw = inflater.decompress(stream.read(size - 1), 2**20)
    if not inflater.eof:
        return ''
    # WORLD_SURFACE contains 256 heights relative to -64, seven 9-bit fields per long.
    tag = b'\x0c\x00\x0dWORLD_SURFACE\x00\x00\x00\x25'
    offset = raw.index(tag, raw.index(b'\x0a\x00\x0aHeightmaps')) + len(tag)
    words = struct.unpack_from('>37Q', raw, offset)
    values = []
    for row in range(2, 16, 4):
        for col in range(2, 16, 4):
            i, j = divmod(16 * row + col, 7)
            h = (words[i] >> (9*j)) & 511
            if not 1 <= h <= 384:
                return ''
            values.append(chr(h - 1 + 256))
    return ''.join(values)


def migrate(world, tiles):
    regions = {}
    for key in tiles:
        x, z = map(int, key.split(','))
        regions.setdefault((x >> 5, z >> 5), []).append((key, x, z))
    root = world / 'dimensions/minecraft/overworld/region'
    for (rx, rz), chunks in regions.items():
        try:
            with (root / f'r.{rx}.{rz}.mca').open('rb') as stream:
                for key, x, z in chunks:
                    try:
                        tiles[key] += saved_heights(stream, x, z)
                    except (ValueError, struct.error, zlib.error):
                        continue  # Paper will fill in missing or nonstandard samples.
        except OSError:
            continue


def valid_tiles(data):
    return {k: v for k, v in data.items() if COORDS.fullmatch(k) and TILE.fullmatch(v)}


class Atlas:
    def __init__(self, world, legacy=None):
        self.path = world / 'chank4/atlas.json'
        self.revision = secrets.token_hex(8)
        self.tiles = {}
        self.pins = {}
        self.spawn = saved_spawn(world)
        self.updated = 0
        self.dirty = False
        self.last_save = 0
        self.error = ''
        try:
            if self.path.is_file():
                data = json.loads(self.path.read_bytes())
                pins = {p['id']: marker(p, p['id']) for p in data['pins']
                        if re.fullmatch('[0-9a-f]{12}', p['id'])}
                self.tiles = valid_tiles(data['tiles'])
                if not self.spawn and data.get('spawn'):
                    self.spawn = point(data['spawn']['x'], data['spawn']['z'])
                self.updated = min(int(time.time()), max(0, int(data['updated'])))
                self.pins = pins
            elif legacy and legacy.is_file() and (world / 'level.dat').is_file():
                self.tiles = valid_tiles(json.loads(legacy.read_bytes()))
                migrate(world, self.tiles)
                self.updated = int(legacy.stat().st_mtime)
                self.save()
                # Never re-import an unrelated cache after restoring a pre-atlas world.
                original = legacy.with_suffix('.legacy.json')
                if original.exists():
                    original = legacy.with_suffix(f'.legacy-{time.time_ns()}.json')
                legacy.rename(original)
        except (ValueError, TypeError, KeyError, AttributeError, OSError) as exc:
            print('Atlas:', exc)
            self.error = 'Не удалось прочитать карту. Проверь файлы карты на сервере.'

    def summary(self):
        return dict(revision=self.revision, count=len(self.tiles), spawn=self.spawn,
                    pins=list(self.pins.values()), updated=self.updated, error=self.error)

    def save(self):
        if self.error:
            raise ValueError(self.error)
        self.path.parent.mkdir(exist_ok=True, parents=True)
        data = dict(tiles=self.tiles, spawn=self.spawn, pins=list(self.pins.values()), updated=self.updated)
        write(self.path, json.dumps(data, ensure_ascii=False, separators=(',', ':')))
        self.dirty = False
        self.last_save = time.monotonic()

    def update(self, tiles, spawn):
        changes = {k: v for k, v in valid_tiles(tiles).items() if v != self.tiles.get(k)}
        if changes:
            self.tiles.update(changes)
            if len(self.tiles) > 12000:
                self.tiles = dict(list(self.tiles.items())[-10000:])
            self.revision = secrets.token_hex(8)
            self.updated = int(time.time())
        if changes or self.spawn != spawn:
            self.spawn = spawn
            self.dirty = True
        if self.dirty and not self.error and time.monotonic() - self.last_save >= 60:
            self.save()

    def change(self, data):
        key = data.get('id')
        if key is not None and key not in self.pins:
            raise ValueError('Метка уже удалена')
        pins = self.pins.copy()
        if data['op'] == 'unpin':
            removed = pins.pop(key)
            event = 'Метка удалена · ' + removed['name']
        else:
            if key is None:
                if len(pins) >= LIMIT:
                    raise ValueError(f'На карте уже {LIMIT} меток')
                key = secrets.token_hex(6)
            pins[key] = marker(data, key)
            event = 'Метка на карте · ' + pins[key]['name']
        previous, self.pins = self.pins, pins
        try:
            self.save()
        except Exception:
            self.pins = previous
            raise
        return event
