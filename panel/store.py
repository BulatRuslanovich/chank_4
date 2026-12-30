import hashlib
import hmac
import json
import os
import re
import secrets
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(os.environ.get('CHANK_HOME', '/state'))
GAME = ROOT / 'game'
APP = Path(__file__).resolve().parents[1]
NAME = re.compile(r'[A-Za-z0-9_]{3,16}')
LOCK = threading.RLock()
PASSWORD_SLOTS = threading.BoundedSemaphore(3)


def write(path, text):
    """Replace a complete file in the same directory without following a stale temporary link."""
    with tempfile.NamedTemporaryFile(dir=path.parent, mode='w', newline='', encoding='utf8', delete=False) as out:
        temp = Path(out.name)
        try:
            out.write(text)
            out.flush()
            os.fsync(out.fileno())
        except Exception:
            out.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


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

    def authenticate(self, name, password, code, *, active=lambda: True):
        if not isinstance(password, str) or not 8 <= len(password) <= 64 or not isinstance(code, str):
            return False
        with PASSWORD_SLOTS:
            with LOCK:
                if not active() or not self.allowed(name):
                    return False
                now = time.monotonic()
                recent = [t for t in self.attempts.get(name, []) if now - t < 120]
                if len(recent) >= 5:
                    return False
                self.attempts[name] = recent + [now]
                member = self.member(name)
                encoded, pending = member['hash'], member['pending']
            if not matches(code if pending else password, encoded):
                return False
            new_hash = digest(password) if pending else None
            with LOCK:
                # A password reset, ban or restarted Paper invalidates the response.
                if (not active() or not self.allowed(name) or self.member(name) is not member
                        or member['hash'] != encoded):
                    return False
                if pending:
                    member.update(hash=new_hash, pending=False, expires=0)
                self.attempts.pop(name, None)
                member['last'] = int(time.time())
                self.event('Вход · ' + name)
                return True
