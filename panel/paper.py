"""PaperMC releases. Never accept a download URL or checksum from a browser."""
from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import build_opener, HTTPRedirectHandler, Request
from zipfile import BadZipFile, ZipFile

UA = 'Chank4/1.7 (https://github.com/BulatRuslanovich/chank_4)'
API = 'https://fill.papermc.io/v3/projects/paper'
DEFAULT = '26.3'
# Values from the official server distribution's version.json. Only add releases
# after verifying access, world layout, rules, the plugin set and the proxy.
RELEASES = {
    '26.3': dict(protocol=777, data=5023, java=25),
    '26.2': dict(protocol=776, data=4903, java=25),
}
CHANK = '1.7'
SKINS = {
    'version': '15.12.7', 'minecraft': ('26.2', '26.3'),
    'url': 'https://cdn.modrinth.com/data/TsLS8Py5/versions/kDI5xf0m/SkinsRestorer.jar',
    'sha512': 'd1c94139236f5a436502fd0fe4f28418b6971d92d5dec957776ecaeb49ad279bdc39820c54b89e1a79ba40aaee1a0716e3ff4f56127f4fbf205002f66f159628',
}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(url):
    opener = build_opener(NoRedirect())
    req = Request(url, headers={'User-Agent': UA})
    timeout = 12 if url.startswith(API) else 30
    for attempt in range(2):
        try:
            return opener.open(req, timeout=timeout)
        except HTTPError as exc:
            # HTTPError owns the response stream. Callers need only the status.
            exc.close()
            raise
        except (URLError, TimeoutError, ConnectionError) as exc:
            # Only retry a failed connection. Certificate failures are final.
            if attempt or not isinstance(getattr(exc, 'reason', exc), (TimeoutError, ConnectionError)):
                raise
            time.sleep(1)


def catalog_json(url):
    if not url.startswith(API + '/') and url != API:
        raise ValueError('Неизвестный каталог')
    with request(url) as response:
        data = response.read(4 * 1024 * 1024 + 1)
    if len(data) > 4 * 1024 * 1024:
        raise ValueError('Ответ PaperMC слишком большой')
    try:
        return json.loads(data)
    except ValueError as exc:
        raise ValueError('PaperMC вернул повреждённый каталог. Попробуй обновить его позже') from exc


@dataclass(frozen=True)
class Build:
    minecraft: str
    build: int
    sha256: str
    size: int

    def __post_init__(self):
        if (self.minecraft not in RELEASES or type(self.build) is not int or not 1 <= self.build <= 9999999
                or not re.fullmatch('[a-f0-9]{64}', self.sha256)
                or type(self.size) is not int or not 0 < self.size <= 256 * 1024**2):
            raise ValueError('Неверные данные сборки Paper')

    @property
    def filename(self):
        return f'paper-{self.minecraft}-{self.build}.jar'

    @property
    def url(self):
        return f'https://fill-data.papermc.io/v1/objects/{self.sha256}/{self.filename}'

    def public(self):
        return asdict(self) | RELEASES[self.minecraft]

    def verify(self, path):
        if path.is_symlink() or not path.is_file() or path.stat().st_size != self.size:
            raise ValueError('Файл Paper отсутствует или имеет неверный размер. Скачай сборку заново')
        with path.open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != self.sha256:
                raise ValueError('SHA-256 Paper не совпал. Скачай сборку заново')
        try:
            with ZipFile(path) as jar:
                if 'META-INF/MANIFEST.MF' not in jar.namelist():
                    raise ValueError('Нет манифеста Paper')
        except BadZipFile as exc:
            raise ValueError('Повреждён JAR Paper') from exc

    def install(self, path, progress=None, source=None):
        """Publish only a complete verified jar. A failed transfer preserves any existing file."""
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            try:
                self.verify(path)
                return
            except ValueError:
                pass
        if shutil.disk_usage(path.parent).free < self.size + 256 * 1024**2:
            raise ValueError('Недостаточно места для Paper')
        with tempfile.TemporaryDirectory(dir=path.parent) as stage:
            partial = Path(stage) / 'server.part'
            deadline = time.monotonic() + 300
            with (source.open('rb') if source else request(self.url)) as stream, partial.open('wb') as out:
                while data := stream.read(256 * 1024):
                    if out.tell() + len(data) > self.size or time.monotonic() > deadline:
                        raise ValueError('Превышен размер файла или время загрузки Paper')
                    out.write(data)
                    if progress:
                        progress(out.tell())
                out.flush()
                os.fsync(out.fileno())
            self.verify(partial)
            partial.replace(path)


def stable(version):
    if version not in RELEASES:
        raise ValueError('Эта версия Minecraft не проверена')
    builds = []
    for item in catalog_json(f'{API}/versions/{version}/builds'):
        if item['channel'] != 'STABLE':
            continue
        file = item['downloads']['server:default']
        build = Build(version, item['id'], file['checksums']['sha256'], file['size'])
        if file['name'] != build.filename or file['url'] != build.url:
            raise ValueError('Неожиданный источник сборки Paper')
        builds.append(build)
    return sorted(builds, key=lambda x: x.build, reverse=True)


def catalog():
    """Only numeric releases. Report newer releases blocked by our compatibility matrix."""
    versions = catalog_json(API)['versions']
    available = {v for group in versions.values() for v in group if re.fullmatch(r'\d{1,3}(?:\.\d{1,3}){1,2}', v)}
    result, blocked = [], {}
    for version in RELEASES:
        options = stable(version) if version in available else []
        if not options:
            blocked[version] = 'Нет стабильных сборок Paper'
        result.extend(options)
    for version in sorted(available.difference(RELEASES), key=version_key, reverse=True)[:6]:
        if version_key(version) < version_key(min(RELEASES, key=version_key)):
            blocked[version] = 'Нужен более новый API для Chank и рабочая версия плагинов'
            break
        blocked[version] = 'Не проверены Chank, плагины, формат мира и протокол'
    return result, blocked


def version_key(version):
    return tuple(map(int, version.split('.')))


def java_version():
    try:
        version = subprocess.run(['java', '-version'], capture_output=True, timeout=8, text=True, check=True)
        match = re.search(r'version "(\d+)', version.stderr + version.stdout)
        return int(match[1]) if match else None
    except (OSError, subprocess.SubprocessError):
        return None
