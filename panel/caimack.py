"""Read the optional local Caimack music mount. Only Chank's own files are writable."""
from dataclasses import dataclass
import hashlib
from pathlib import Path
import subprocess
import tempfile
import threading

from discs import MAX_BYTES


@dataclass(frozen=True)
class Entry:
    path: Path
    stamp: tuple
    info: dict


def metadata(path):
    from mutagen import MutagenError
    from mutagen.flac import FLAC
    from mutagen.mp3 import MP3
    try:
        audio = FLAC(path) if path.suffix.lower() == '.flac' else MP3(path)
        if not audio.info.length:
            raise ValueError('Нет данных трека')
        if isinstance(audio, FLAC):
            pictures = audio.pictures
            title, artist, album = (audio.get(tag, []) for tag in ('title', 'artist', 'album'))
        else:
            pictures = audio.tags.getall('APIC') if audio.tags else []
            title, artist, album = ((audio.tags or {}).get(tag, []) for tag in ('TIT2', 'TPE1', 'TALB'))
        cover = next((p.data for p in pictures if p.type == 3), pictures[0].data if pictures else None)
        mime = None
        if cover and len(cover) <= 16 * 1024 * 1024:
            if cover.startswith(b'\xff\xd8\xff'):
                mime = 'image/jpeg'
            elif cover.startswith(b'\x89PNG\r\n\x1a\n'):
                mime = 'image/png'
            elif cover[:4] == b'RIFF' and cover[8:12] == b'WEBP':
                mime = 'image/webp'
        def text(values):
            return ' '.join(', '.join(map(str, values)).split())[:256]
        info = dict(title=text(title) or path.stem, artist=text(artist) or 'Неизвестный исполнитель',
                    album=text(album), seconds=round(audio.info.length), cover=bool(mime),
                    format=path.suffix[1:].upper())
        return info, (cover, mime)
    except MutagenError as exc:
        raise ValueError('Не удалось прочитать теги трека') from exc


class Library:
    def __init__(self, root=Path('/caimack')):
        self.root = root
        self.entries = None
        self.scanning = threading.Lock()
        self.converting = threading.Lock()

    def catalog(self, refresh=False):
        if not self.root.is_dir():
            return dict(connected=False, tracks=[])
        with self.scanning:
            if refresh or self.entries is None:
                old = self.entries or {}
                entries = {}
                for path in self.root.rglob('*'):
                    if path.suffix.lower() not in ('.flac', '.mp3') or path.is_symlink() or not path.is_file():
                        continue
                    try:
                        if not path.resolve().is_relative_to(self.root):
                            continue
                        stat = path.stat()
                        stamp = (stat.st_size, stat.st_mtime_ns)
                        key = hashlib.sha256(str(path.relative_to(self.root)).encode()).hexdigest()
                        if key in old and old[key].stamp == stamp:
                            entries[key] = old[key]
                        else:
                            info, _ = metadata(path)
                            entries[key] = Entry(path, stamp, info | dict(id=key))
                    except (OSError, ValueError):
                        continue
                self.entries = entries
        tracks = sorted((e.info for e in self.entries.values()), key=lambda e: e['artist'].casefold())
        return dict(connected=True, tracks=tracks)

    def find(self, key):
        entry = (self.entries or {}).get(key)
        if entry and not entry.path.is_symlink() and entry.path.resolve().is_relative_to(self.root):
            stat = entry.path.stat()
            if entry.stamp == (stat.st_size, stat.st_mtime_ns):
                return entry
        raise ValueError('Трек недоступен. Обнови каталог Caimack')

    def cover(self, key):
        _, (image, mime) = metadata(self.find(key).path)
        if not mime:
            raise ValueError('Нет обложки')
        return image, mime

    def import_track(self, discs, data, authorized):
        entry = self.find(data['id'])
        if not self.converting.acquire(False):
            raise ValueError('Дождись импорта предыдущего трека')
        try:
            with tempfile.TemporaryDirectory() as temp:
                path = entry.path
                if entry.info['format'] == 'FLAC':
                    if entry.info['seconds'] > MAX_BYTES // 24000:
                        raise ValueError('После конвертации трек превысит 50 МБ')
                    path = Path(temp) / 'track.mp3'
                    try:
                        subprocess.run(['sox', '-R', '-G', '-t', 'flac', str(entry.path),
                                        '-c', '2', '-r', '48000', '-C', '192', str(path)],
                                       stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                       timeout=120, check=True)
                    except (subprocess.SubprocessError, OSError) as exc:
                        raise ValueError('Не удалось преобразовать FLAC в MP3') from exc
                with path.open('rb') as stream:
                    return discs.upload(stream, path.stat().st_size, data['title'], data['artist'], authorized, reuse=True)
        finally:
            self.converting.release()
