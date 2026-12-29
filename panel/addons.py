"""Pinned Paper plugins. Only the image build downloads code."""
import json
from pathlib import Path
import shutil

CATALOG = json.loads(Path(__file__).with_suffix('.json').read_text())
BUNDLE = Path(__file__).resolve().parents[1] / 'addons'


def selection(cfg):
    saved = cfg.get('addons', {})
    selected = {name: saved.get(name, True) for name in CATALOG}
    selected['packetevents'] = selected['CustomDiscs'] = selected['voicechat'] and selected['CustomDiscs']
    return selected


def configure(store, name, enabled):
    if name not in CATALOG or name == 'packetevents' or type(enabled) is not bool:
        raise ValueError('Проверь название плагина и его состояние')
    if name == 'CustomDiscs' and enabled and not selection(store.data)['voicechat']:
        raise ValueError('Сначала включи Simple Voice Chat')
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
