"""Pinned Paper plugins. Only the image build downloads code."""
import json
import os
from pathlib import Path
import shutil
import tempfile

CATALOG = json.loads(Path(__file__).with_suffix('.json').read_text())
BUNDLE = Path(__file__).resolve().parents[1] / 'addons'
MANAGED = {'Chunky', 'MiniMOTD'}


def selection(cfg):
    saved = cfg.get('addons', {})
    selected = {name: saved.get(name, True) for name in CATALOG}
    selected.update(dict.fromkeys(MANAGED, True))
    selected['packetevents'] = selected['CustomDiscs'] = selected['voicechat'] and selected['CustomDiscs']
    return selected


def configure(store, name, enabled):
    if name not in CATALOG or name in MANAGED or name == 'packetevents' or type(enabled) is not bool:
        raise ValueError('Проверь название плагина и его состояние')
    if name == 'CustomDiscs' and enabled and not selection(store.data)['voicechat']:
        raise ValueError('Сначала включи Simple Voice Chat')
    store.data.setdefault('addons', {})[name] = enabled
    store.event(('Включён' if enabled else 'Отключён') + ' при следующем запуске · ' + name)


def install(plugins, selected):
    directory(plugins)
    for name in CATALOG:
        target = plugins / ('Chank4-' + name + '.jar')
        if not selected[name]:
            target.unlink(missing_ok=True)
            continue
        for source in (BUNDLE / name).rglob('*'):
            if source.is_file():
                folder = directory(plugins, *source.parent.relative_to(BUNDLE).parts)
                dest = folder / source.name
                if not dest.exists():
                    copy(source, dest)
        copy(BUNDLE / (name + '.jar'), target)


def directory(root, *children):
    """Do not follow a link when populating presets in a persistent volume."""
    path = root
    for child in ('', *children):
        path /= child
        if path.is_symlink():
            raise ValueError('Недопустимая ссылка в каталоге плагинов · ' + path.name)
        path.mkdir(exist_ok=True)
    return path


def identical(source, dest):
    if not dest.is_file() or source.stat().st_size != dest.stat().st_size:
        return False
    with source.open('rb') as original, dest.open('rb') as current:
        while chunk := original.read(256 * 1024):
            if current.read(len(chunk)) != chunk:
                return False
        return not current.read(1)


def copy(source, dest):
    # Leave unchanged jars in place. Paper can reuse its plugin caches on wake.
    if not dest.is_symlink() and identical(source, dest):
        return
    out = tempfile.NamedTemporaryFile(dir=dest.parent, delete=False)
    temp = Path(out.name)
    try:
        with out, source.open('rb') as stream:
            shutil.copyfileobj(stream, out, length=256 * 1024)
            out.flush()
            os.fsync(out.fileno())
        temp.replace(dest)
    finally:
        temp.unlink(missing_ok=True)
