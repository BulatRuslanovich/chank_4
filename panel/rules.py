"""Read 26.3 dimension snapshots. Apply validated edits through Paper and await its reply."""
import gzip
import secrets
import struct
import threading
import zlib

from rulebook import CATALOG, RULES
from store import LOCK

WORLDS = {'overworld': 'Верхний мир', 'the_nether': 'Незер', 'the_end': 'Энд'}


def saved_rules(path):
    """The data compound in game_rules.dat is a flat list of byte and int tags."""
    try:
        with gzip.open(path) as stream:
            raw = stream.read(65536)
        data = raw.index(b'\x0a\x00\x04data') + 7
        values = {}
        while raw[data]:
            tag, size = struct.unpack_from('>BH', raw, data)
            data += 3
            key = raw[data:data+size].decode()
            data += size
            if tag == 1 and raw[data] in (0, 1):
                value = bool(raw[data])
                data += 1
            elif tag == 3:
                value, = struct.unpack_from('>i', raw, data)
                data += 4
            else:
                return {}
            if key.startswith('minecraft:'):
                values[key.removeprefix('minecraft:')] = value
        return values
    except (OSError, EOFError, IndexError, ValueError, struct.error, zlib.error):
        return {}


def display(value):
    if type(value) is int:
        return str(value)
    return 'вкл' if value else 'выкл'


def validate(worlds, world, changes):
    if world not in WORLDS or world not in worlds:
        raise ValueError('Измерение недоступно')
    if not isinstance(changes, dict) or not changes:
        raise ValueError('Выбери правила для изменения')
    after = {}
    for key, edit in changes.items():
        rule = RULES.get(key)
        if not rule or key not in worlds[world] or not isinstance(edit, dict):
            raise ValueError('Неизвестное правило')
        before, value = edit.get('before'), edit.get('after')
        if type(before) is not type(rule.default) or before != worlds[world][key]:
            raise ValueError(f'«{rule.title}» уже изменилось. Проверь текущее значение.')
        if not rule.accepts(value):
            raise ValueError(f'«{rule.title}» — недопустимое значение')
        if before != value:
            after[key] = value
    if not after:
        raise ValueError('Значения не изменились')
    return after


class WorldRules:
    def __init__(self, path):
        self.path = path / 'dimensions/minecraft'
        self.revision = secrets.token_hex(8)
        self.worlds = {}
        self.changed = threading.Condition(LOCK)
        self.busy = False
        self.reload()

    def reload(self):
        self.update({name: saved_rules(self.path/name/'data/minecraft/game_rules.dat') for name in WORLDS})

    def update(self, worlds):
        current = {}
        for world, values in worlds.items():
            if world not in WORLDS or not values:
                continue
            current[world] = {key: value for key, value in values.items()
                              if key in RULES and type(value) is type(RULES[key].default)}
        with self.changed:
            if current != self.worlds:
                self.worlds = current
                self.revision = secrets.token_hex(8)
                self.changed.notify_all()

    def view(self):
        return dict(catalog=CATALOG, worlds=self.worlds, revision=self.revision)

    def apply(self, game, world, changes):
        with self.changed:
            if self.busy or game.status() != 'online' or game.closing:
                raise ValueError('Дождись готовности сервера')
            values = validate(self.worlds, world, changes)
            proc = game.proc
            self.busy = True
            try:
                prefix = f'minecraft:execute in minecraft:{world} run minecraft:gamerule'
                for key, value in values.items():
                    game.send(f'{prefix} minecraft:{key} {str(value).lower()}')

                def applied():
                    return all(self.worlds.get(world, {}).get(k) == v for k, v in values.items())

                # Release the shared RLock while waiting for the Chank heartbeat.
                self.changed.wait_for(lambda: game.proc is not proc or applied(), timeout=7)
                if game.proc is not proc or not applied():
                    game.store.event('Не все изменения подтверждены · ' + WORLDS[world])
                    raise ValueError('Сервер не подтвердил все изменения. Сверь значения перед повтором.')
                summary = ', '.join(
                    f"{RULES[k].title} {display(changes[k]['before'])} → {display(v)}"
                    for k, v in values.items())
                game.store.event(f'Правила · {WORLDS[world]} · {summary}')
                return {}
            finally:
                self.busy = False
