"""Chank stores indexed map pixels only. Paper owns the copies attached to a world."""
import hashlib
import json
from pathlib import Path
import re

from store import LOCK, write

MAX_BYTES = 2 + 8 * 8 * 128 * 128


class Paintings:
    def __init__(self, folder: Path, store):
        self.folder = folder
        self.store = store
        self.index = folder / 'catalog.json'

    def entries(self):
        return json.loads(self.index.read_text()) if self.index.exists() else {}

    def gallery(self):
        palette = self.folder / 'palette.json'
        return dict(palette=json.loads(palette.read_text()) if palette.exists() else [],
                    paintings=list(self.entries().values())[::-1])

    def find(self, key):
        if not isinstance(key, str) or not re.fullmatch('[a-f0-9]{64}', key):
            raise ValueError('Неизвестная картина')
        entry = self.entries().get(key)
        path = self.folder / (key + '.pixels')
        if not entry or path.is_symlink() or not path.is_file():
            raise ValueError('Картина не найдена')
        return entry, path

    def add(self, data, title, authorized):
        if not title.strip() or not title.isprintable() or len(title) > 100:
            raise ValueError('Укажи название до 100 знаков')
        if len(data) < 3:
            raise ValueError('Неполная картина')
        width, height = data[:2]
        if (not 1 <= width <= 8 or not 1 <= height <= 8 or len(data) != 2 + width*height*16384
                or min(data[2:]) < 4 or max(data[2:]) >= 248):
            raise ValueError('Неверные размеры или палитра картины')
        key = hashlib.sha256(data).hexdigest()
        entry = dict(id=key, title=title.strip(), width=width, height=height)
        with LOCK:
            if not authorized():
                raise ValueError('Войди в панель заново')
            entries = self.entries()
            if key in entries:
                return entries[key]
            self.folder.mkdir(parents=True, exist_ok=True)
            path = self.folder / (key + '.pixels')
            tmp = path.with_suffix('.tmp')
            tmp.write_bytes(data)
            tmp.replace(path)
            write(self.index, json.dumps(entries | {key: entry}, ensure_ascii=False))
            self.store.event('Добавлена картина · ' + entry['title'])
            return entry

    def remove(self, key):
        entry, path = self.find(key)
        entries = self.entries()
        del entries[key]
        write(self.index, json.dumps(entries, ensure_ascii=False))
        path.unlink()
        self.store.event('Удалена картина · ' + entry['title'])
