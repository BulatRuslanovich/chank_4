"""Private MP3 library for CustomDiscs."""
import hashlib
import json
import re
import tempfile
import threading
from pathlib import Path

from store import LOCK, write

MAX_BYTES = 50 * 1024 * 1024
KEY = re.compile('[a-f0-9]{64}')


def duration(stream, size):
    """Walk Layer III frames, including VBR and ID3v2 tags after Info frames."""
    stream.seek(0)
    rates = (44100, 48000, 32000)
    mpeg1 = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320)
    mpeg2 = (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)
    frames = 0
    seconds = 0
    while stream.tell() < size:
        header = stream.read(4)
        if header.startswith(b'ID3'):
            header += stream.read(6)
            if len(header) < 10 or any(n > 127 for n in header[6:]):
                raise ValueError('Повреждён заголовок MP3')
            length = 0
            for n in header[6:]:
                length = (length << 7) | n
            stream.seek(length + (10 if header[3] == 4 and header[5] & 16 else 0), 1)
            continue
        if header.startswith(b'TAG') or header == b'APET' or header == bytes(4):
            break
        if len(header) != 4 or header[0] != 255 or header[1] & 0xE6 != 0xE2:
            raise ValueError('Ожидается MP3 без повреждённых кадров')
        version = (header[1] >> 3) & 3
        bitrate, rate = header[2] >> 4, (header[2] >> 2) & 3
        if version == 1 or bitrate in (0, 15) or rate == 3:
            raise ValueError('Неподдерживаемый формат MP3')
        hz = rates[rate] // (4, 0, 2, 1)[version]
        kbps = (mpeg1 if version == 3 else mpeg2)[bitrate]
        samples = 1152 if version == 3 else 576
        frame = samples * 125 * kbps // hz + ((header[2] >> 1) & 1)
        stream.seek(frame - 4, 1)
        seconds += samples / hz
        frames += 1
    if frames < 3 or stream.tell() > size:
        raise ValueError('Файл неполный или не содержит MP3')
    return max(1, round(seconds))


def labels(title, artist):
    if any(not isinstance(s, str) or not s.strip() or len(s) > 64 or not s.isprintable()
           for s in (title, artist)):
        raise ValueError('Название и исполнитель должны занимать по одной строке до 64 знаков')
    return dict(title=title.strip(), artist=artist.strip())


class Discs:
    def __init__(self, folder, store):
        self.music = folder / 'musicdata'
        self.index = folder / 'chank4.json'
        self.store = store
        self.uploading = threading.Lock()

    def tracks(self):
        return json.loads(self.index.read_text()) if self.index.exists() else {}

    def path(self, key):
        if not isinstance(key, str) or not KEY.fullmatch(key):
            raise ValueError('Неизвестная пластинка')
        return self.music / (key + '.mp3')

    def find(self, key):
        path = self.path(key)
        track = self.tracks().get(key)
        if not track or path.is_symlink() or not path.is_file():
            raise ValueError('Пластинка не найдена')
        return track, path

    def upload(self, stream, length, title, artist, authorized, *, reuse=False):
        track = labels(title, artist)
        if not 0 < length <= MAX_BYTES:
            raise ValueError('Выбери MP3 до 50 МБ')
        if not self.uploading.acquire(False):
            raise ValueError('Дождись завершения загрузки')
        try:
            self.music.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=self.index.parent) as stage:
                source = Path(stage) / 'upload.part'
                with source.open('w+b') as tmp:
                    digest = hashlib.sha256()
                    left = length
                    while left:
                        chunk = stream.read(min(left, 128 * 1024))
                        if not chunk:
                            raise ValueError('Загрузка прервана')
                        tmp.write(chunk)
                        digest.update(chunk)
                        left -= len(chunk)
                    tmp.flush()
                    key = digest.hexdigest()
                    path = self.path(key)
                    track.update(id=key, size=length, seconds=duration(tmp, length))
                with LOCK:
                    if not authorized():
                        raise ValueError('Войди в панель заново')
                    catalog = self.tracks()
                    if key in catalog and path.exists():
                        if reuse:
                            return catalog[key] | {'existing': True}
                        raise ValueError('Этот файл уже есть в коллекции')
                    source.replace(path)
                    write(self.index, json.dumps(catalog | {key: track}, ensure_ascii=False))
                    self.store.event('Добавлена пластинка · ' + track['title'])
                return track
        finally:
            self.uploading.release()

    def remove(self, key):
        path = self.path(key)
        tracks = self.tracks()
        if key not in tracks or path.is_symlink():
            raise ValueError('Пластинка не найдена')
        track = tracks.pop(key)
        path.unlink(missing_ok=True)
        write(self.index, json.dumps(tracks, ensure_ascii=False))
        self.store.event('Удалена пластинка · ' + track['title'])
