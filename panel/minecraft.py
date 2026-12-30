"""Verify Paperclip's vanilla dependency while the previous world is still running."""
from dataclasses import dataclass
import hashlib
from http.client import IncompleteRead
import os
from pathlib import Path
import tempfile
import time
from urllib.error import URLError
from zipfile import BadZipFile, ZipFile

import paper


@dataclass(frozen=True)
class ServerJar:
    size: int
    object_id: str
    sha256: str

    @property
    def url(self):
        return f'https://piston-data.mojang.com/v1/objects/{self.object_id}/server.jar'

    def matches(self, path):
        if path.is_symlink() or not path.is_file() or path.stat().st_size != self.size:
            return False
        with path.open('rb') as stream:
            return hashlib.file_digest(stream, 'sha256').hexdigest() == self.sha256

    def download(self, path, progress):
        deadline = time.monotonic() + 300
        try:
            with paper.request(self.url) as stream, path.open('xb') as out:
                while chunk := stream.read(1024**2):
                    if out.tell() + len(chunk) > self.size or time.monotonic() > deadline:
                        raise ValueError('Превышен размер файла или время загрузки Minecraft')
                    out.write(chunk)
                    progress(out.tell(), self.size)
                out.flush()
                os.fsync(out.fileno())
        except (URLError, TimeoutError, ConnectionError, IncompleteRead) as exc:
            raise ValueError('Не удалось скачать Minecraft с сервера Mojang. Проверь сеть и повтори запрос') from exc
        if not self.matches(path):
            raise ValueError('Не совпал размер или SHA-256 файла Minecraft')


# Pinned against the official server distributions used for paper.RELEASES.
SERVERS = {
    '26.2': ServerJar(60894273, '823e2250d24b3ddac457a60c92a6a941943fcd6a',
                      'cdacdfb25898de5e4b4b0e5ddcc2722f77067e46605709c2d886c000ebb63ec5'),
    '26.3': ServerJar(62294556, '33680f5f2ac32864d6d7cf5e56a705fdb3e05f4c',
                      'd052f14d7a173734fba553711e5b570162e2f2a313267ee31a21b975a679be64'),
}


def prefetch(jar, version, game, progress):
    """Return a staged replacement only if the live cache cannot be reused."""
    server = SERVERS.get(version)
    if not server:
        raise ValueError('Серверный файл Minecraft для этой версии не проверен')
    name = f'mojang_{version}.jar'
    expected = f'{server.sha256}\t{server.url}\t{name}'.encode()
    try:
        with ZipFile(jar) as bundle:
            info = bundle.getinfo('META-INF/download-context')
            if info.file_size != len(expected) or bundle.read(info) != expected:
                raise ValueError('Эта сборка Paper требует непроверенный файл Minecraft')
    except (BadZipFile, KeyError) as exc:
        raise ValueError('Не удалось определить зависимость Paper от Minecraft') from exc

    cache = game / 'cache'
    if cache.is_symlink() or (cache / name).is_symlink():
        raise ValueError('Проверь ссылки в кэше Minecraft')
    if server.matches(cache / name):
        return None
    staged = jar.parent / name
    if not server.matches(staged):
        progress(0, server.size)
        with tempfile.TemporaryDirectory(dir=jar.parent) as temp:
            part = Path(temp) / name
            server.download(part, progress)
            part.replace(staged)
    return staged
