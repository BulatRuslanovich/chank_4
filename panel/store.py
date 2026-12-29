import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
from pathlib import Path

ROOT = Path(os.environ.get('CHANK_HOME', '/state'))
GAME = ROOT / 'game'
APP = Path(__file__).resolve().parents[1]
NAME = re.compile(r'[A-Za-z0-9_]{3,16}')
LOCK = threading.RLock()


def write(path, text):
    temp = path.with_suffix(path.suffix + '.new')
    temp.write_text(text, encoding='utf8')
    temp.replace(path)


def digest(value, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + ':' + hashlib.scrypt(value.encode(), salt=salt.encode(), n=16384,
                                        r=8, p=1, dklen=32).hex()


def matches(value, encoded):
    return hmac.compare_digest(digest(value, encoded.split(':')[0]), encoded)


class Store:
    def __init__(self, path):
        self.path = path
        self.data = json.loads(path.read_text()) if path.exists() else {
            'members': {}, 'audit': [], 'sleep': 15, 'skins': True,
            'view': 10, 'simulation': 8, 'difficulty': 'normal',
            'mode': 'sleep', 'keep': 5}
        self.data.pop('pvp', None)  # Actual PvP is a per-dimension gamerule.
        self.attempts = {}

    def save(self):
        write(self.path, json.dumps(self.data, ensure_ascii=False, indent=2))

    def event(self, message):
        log = self.data['audit']
        log.insert(0, [int(time.time()), message])
        del log[300:]
        self.save()

    def public(self):
        members = [{k: v for k, v in m.items() if k != 'hash'} | {'name': name}
                   for name, m in self.data['members'].items()]
        return self.data | {'members': members}

    def member(self, name):
        return self.data['members'].get(name, {})

    def allowed(self, name):
        member = self.member(name)
        return bool(member and not member['banned'] and
                    (not member['pending'] or member['expires'] > time.time()))

    def change(self, action, name, reason=''):
        if not NAME.fullmatch(name):
            raise ValueError('Ник должен содержать 3–16 латинских букв, цифр или знаков _')
        db = self.data['members']
        labels = {'invite': 'Приглашение', 'reset': 'Новый код', 'remove': 'Доступ отозван',
                  'ban': 'Бан', 'unban': 'Разбан', 'mute': 'Мут', 'unmute': 'Снятие мута'}
        if action == 'invite':
            if name.lower() in {n.lower() for n in db}:
                raise ValueError('Ник уже занят')
            db[name] = dict(banned=False, muted=False)
        elif name not in db:
            raise ValueError('Нет такого игрока')
        result = {}
        if action in ('invite', 'reset'):
            code = secrets.token_urlsafe(12)
            db[name].update(pending=True, hash=digest(code), expires=int(time.time()) + 86400)
            self.attempts.pop(name, None)
            result['code'] = code
        elif action == 'remove':
            del db[name]
        elif action in ('ban', 'unban'):
            db[name]['banned'] = action == 'ban'
        elif action in ('mute', 'unmute'):
            db[name]['muted'] = action == 'mute'
        self.event(f'{labels[action]} · {name} {reason}'.rstrip())
        return result

    def authenticate(self, name, password, code):
        with LOCK:
            if not self.allowed(name) or not 8 <= len(password) <= 64:
                return False
            now = time.monotonic()
            recent = [t for t in self.attempts.get(name, []) if now - t < 120]
            if len(recent) >= 5:
                return False
            member = self.member(name)
            if not matches(code if member['pending'] else password, member['hash']):
                self.attempts[name] = recent + [now]
                return False
            if member['pending']:
                member.update(hash=digest(password), pending=False, expires=0)
            self.attempts.pop(name, None)
            member['last'] = int(time.time())
            self.event('Вход · ' + name)
            return True
