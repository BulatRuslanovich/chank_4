"""Bounded NBT reader for the release identity of a stopped Paper world."""
from dataclasses import dataclass
import gzip
import re
import zipfile
import zlib

from paper import RELEASES
from worldzip import WORLDS

MAX_LEVEL = 4 * 1024**2
UNKNOWN = 'Не удалось подтвердить версию мира по level.dat'
DOWNGRADE = 'Существующий мир новее. Выбери совместимую копию или создай отдельный мир'


class NBT:
    def __init__(self, data):
        self.data = memoryview(data)
        self.index = 0

    def take(self, n):
        if n < 0 or self.index + n > len(self.data):
            raise ValueError(UNKNOWN)
        start = self.index
        self.index += n
        return self.data[start:self.index]

    def number(self, size):
        return int.from_bytes(self.take(size), 'big', signed=size == 4)

    def string(self):
        # NBT uses modified UTF-8. Only ASCII keys and version strings are needed.
        return bytes(self.take(self.number(2))).decode('utf8', errors='replace')

    def read(self, tag, depth=0):
        if depth > 32:
            raise ValueError(UNKNOWN)
        if tag in (1, 2, 3):
            return self.number(1 << (tag - 1))
        if tag in (4, 5, 6):
            self.take(4 if tag == 5 else 8)
        elif tag in (7, 11, 12):
            self.take(self.number(4) * {7: 1, 11: 4, 12: 8}[tag])
        elif tag == 8:
            return self.string()
        elif tag == 9:
            kind, count = self.number(1), self.number(4)
            if not 0 <= count <= 65536:
                raise ValueError(UNKNOWN)
            for _ in range(count):
                self.read(kind, depth + 1)
        elif tag == 10:
            fields = {}
            while kind := self.number(1):
                key = self.string()
                if key in fields or len(fields) > 4096:
                    raise ValueError(UNKNOWN)
                fields[key] = self.read(kind, depth + 1)
            return fields
        else:
            raise ValueError(UNKNOWN)


@dataclass(frozen=True)
class WorldVersion:
    minecraft: str
    build: int

    def check(self, target, *, exact=False):
        if exact and self.minecraft != target.minecraft:
            raise ValueError('Копия должна быть сделана в выбранной версии Minecraft')
        if (RELEASES[self.minecraft]['data'], self.build) > (RELEASES[target.minecraft]['data'], target.build):
            raise ValueError(DOWNGRADE)


def read_level(stream):
    try:
        with gzip.GzipFile(fileobj=stream) as gz:
            raw = gz.read(MAX_LEVEL + 1)
        if not raw or len(raw) > MAX_LEVEL:
            raise ValueError(UNKNOWN)
        nbt = NBT(raw)
        if nbt.number(1) != 10 or nbt.string() != '':
            raise ValueError(UNKNOWN)
        data = nbt.read(10)['Data']
        version = data['Version']
        name = version['Name']
        server = re.match(r'^Paper/([0-9.]+)-(\d+)-', data['Bukkit.Version'])
        if (nbt.index != len(raw) or name not in RELEASES or version['Snapshot'] != 0
                or version['Series'] != 'main' or data['DataVersion'] != RELEASES[name]['data']
                or version['Id'] != data['DataVersion'] or not server or server[1] != name):
            raise ValueError(UNKNOWN)
        return WorldVersion(name, int(server[2]))
    except (OSError, EOFError, zlib.error, KeyError, TypeError, ValueError) as exc:
        raise ValueError(UNKNOWN) from exc


def current(folder):
    # Current Paper stores all dimensions under world/. Older layouts can
    # contain separate roots. Never infer their versions from the overworld.
    live = None
    for world in WORLDS:
        root = folder / world
        if not root.exists() and not root.is_symlink():
            continue
        level = root / 'level.dat'
        if (root.is_symlink() or level.is_symlink() or not level.is_file()
                or level.stat().st_size > MAX_LEVEL):
            raise ValueError(UNKNOWN)
        with level.open('rb') as stream:
            identity = read_level(stream)
        if world == 'world':
            live = identity
        elif identity != live:
            raise ValueError('Не совпадают версии измерений в level.dat')
    return live


def archived(archive):
    try:
        roots = {item.filename.partition('/')[0] for item in archive.infolist()}
        live = None
        for world in WORLDS:
            if world != 'world' and world not in roots:
                continue
            entry = archive.getinfo(world + '/level.dat')
            if entry.file_size > MAX_LEVEL:
                raise ValueError(UNKNOWN)
            with archive.open(entry) as stream:
                identity = read_level(stream)
            if world == 'world':
                live = identity
            elif identity != live:
                raise ValueError('Не совпадают версии измерений в level.dat')
        return live
    except (zipfile.BadZipFile, KeyError, RuntimeError, EOFError, zlib.error) as exc:
        raise ValueError(UNKNOWN) from exc
