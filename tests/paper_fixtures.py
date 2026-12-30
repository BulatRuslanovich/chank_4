"""Small, deterministic fixtures with the actual tag types used by Paper."""
import gzip
import hashlib
from io import BytesIO
import struct
from zipfile import ZipFile

from paper import Build, RELEASES


def level(minecraft='26.2', build=135, *, snapshot=False, series='main', data=None, server=None):
    def text(value):
        raw = value.encode()
        return struct.pack('>H', len(raw)) + raw

    def string(key, value):
        return b'\x08' + text(key) + text(value)

    def number(key, value):
        return b'\x03' + text(key) + struct.pack('>i', value)

    version = RELEASES.get(minecraft, {}).get('data', 9999)
    return gzip.compress(b'\x0a\x00\x00\x0a' + text('Data') +
                         number('DataVersion', version if data is None else data) +
                         string('Bukkit.Version', server or f'Paper/{minecraft}-{build}-test') +
                         b'\x0a' + text('Version') + number('Id', version) + string('Series', series) +
                         string('Name', minecraft) + b'\x01' + text('Snapshot') + bytes([snapshot]) +
                         b'\x00\x00\x00', mtime=0)


def distribution(minecraft='26.2', build=135):
    stream = BytesIO()
    with ZipFile(stream, 'w') as jar:
        jar.writestr('META-INF/MANIFEST.MF', f'Paper {minecraft}-{build}')
    raw = stream.getvalue()
    return Build(minecraft, build, hashlib.sha256(raw).hexdigest(), len(raw)), raw
