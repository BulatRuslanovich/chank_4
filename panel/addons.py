"""Pinned Paper plugins. Only the image build downloads code."""
import json
from pathlib import Path
import shutil

CATALOG = json.loads(Path(__file__).with_suffix('.json').read_text())
BUNDLE = Path(__file__).resolve().parents[1] / 'addons'


def selection(cfg):
    saved = cfg.get('addons', {})
    return {name: saved.get(name, True) for name in CATALOG}


def configure(store, name, enabled):
    if name not in CATALOG or type(enabled) is not bool:
        raise ValueError('Проверь название плагина и его состояние')
    store.data.setdefault('addons', {})[name] = enabled
    store.event(('Включён' if enabled else 'Отключён') + ' при следующем запуске · ' + name)


def install(plugins, selected):
    for name in CATALOG:
        target = plugins / ('Chank4-' + name + '.jar')
        if not selected[name]:
            target.unlink(missing_ok=True)
            continue
        for source in (BUNDLE / name).rglob('*'):
            dest = plugins / source.relative_to(BUNDLE)
            if source.is_file() and not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                copy(source, dest)
        copy(BUNDLE / (name + '.jar'), target)


def copy(source, dest):
    tmp = dest.with_suffix(dest.suffix + '.new')
    shutil.copyfile(source, tmp)
    tmp.replace(dest)
