"""A status ping never starts Paper. Only an allowlisted Login Start may wake it."""
from io import BytesIO
from base64 import b64encode
import motd
from paper import DEFAULT, RELEASES
import json
import select
import socket
import socketserver
import threading
import time
from store import LOCK, NAME

GAME_VERSION = DEFAULT
PROTOCOL = RELEASES[DEFAULT]['protocol']
ICON = 'data:image/png;base64,' + b64encode(motd.ICON_PATH.read_bytes()).decode()


def listing(status, online, config=motd.DEFAULT, version=GAME_VERSION):
    return {'version': {'name': version, 'protocol': RELEASES[version]['protocol']},
            'players': {'max': 10, 'online': online}, 'favicon': ICON,
            'description': motd.description(config, status)}


def number(n):
    if n < 128:
        return bytes([n])
    return bytes([128 | (n & 127)]) + number(n >> 7)


def pack(data):
    return number(len(data)) + data


def take(stream, n):
    if n > 2048:
        raise ValueError()
    data = stream.read(n)
    if len(data) != n:
        raise EOFError()
    return data


def integer(stream):
    n = 0
    for shift in range(0, 35, 7):
        b = take(stream, 1)[0]
        n |= (b & 127) << shift
        if b < 128:
            return n
    raise ValueError()


def packet(stream):
    return take(stream, integer(stream))


def reply(s, obj):
    s.sendall(pack(b'\0' + pack(json.dumps(obj, ensure_ascii=False).encode())))


def reserve(game, sock, protocol, name):
    """Reserve a login under the lifecycle lock. Send client replies after releasing it."""
    with LOCK:
        version = game.versions['Minecraft']
        if protocol != RELEASES[version]['protocol']:
            return f'Chank 4 • Нужна Minecraft Java {version}'
        if not game.store.allowed(name):
            return 'Chank 4 • Нет доступа. Проверь ник и срок приглашения.'
        if game.closing or name in game.peers:
            return 'Сервер или ник занят. Попробуй позже.'
        if game.status() == 'sleep':
            try:
                game.start()
            except (ValueError, OSError) as exc:
                game.fault = (str(exc) if isinstance(exc, ValueError)
                              else 'Ошибка запуска Paper. Проверь хранилище и журнал сервера')
                try:
                    game.store.event('Запуск заблокирован · ' + game.fault)
                except OSError as write_error:
                    print('Wake:', write_error)
                return 'Chank 4 • Мир не запустился. Подробности доступны администратору в панели.'
        if game.status() not in ('online', 'starting'):
            return 'Сервер или ник занят. Попробуй позже.'
        game.peers[name] = sock
        game.active = time.monotonic()
        return ''


class Gate(socketserver.BaseRequestHandler):
    def handle(self):
        try:
            self.connect()
        except (ValueError, EOFError, OSError):
            pass

    def connect(self):
        game = self.server.game
        sock = self.request
        sock.settimeout(6)
        with sock.makefile('rb') as stream:
            raw = packet(stream)
            hello = BytesIO(raw)
            if integer(hello) != 0:
                return
            protocol = integer(hello)
            packet(hello)
            take(hello, 2)
            intent = integer(hello)
            if intent == 1:
                if packet(stream) != b'\0':
                    return
                with LOCK:
                    online = len(game.snapshot.get('players', []))
                    state = game.status()
                    version = game.versions['Minecraft']
                    config = game.cfg.get('motd', motd.DEFAULT)
                reply(sock, listing(state, online, config, version))
                ping = packet(stream)
                if len(ping) == 9 and ping[0] == 1:
                    sock.sendall(pack(ping))
                return
            if intent != 2:
                return
            login = packet(stream)
            data = BytesIO(login)
            if integer(data) != 0:
                return
            name = packet(data).decode('ascii')
            if not NAME.fullmatch(name) or len(data.read()) != 16:
                return
        if reason := reserve(game, sock, protocol, name):
            return reply(sock, {'text': reason})
        try:
            for _ in range(195):
                if game.status() != 'starting':
                    break
                time.sleep(.2)
            with LOCK:
                ready = game.status() == 'online' and not game.closing and game.store.allowed(name)
            if not ready:
                return reply(sock, {'text':'Chank 4 • Мир пока недоступен. Подключись ещё раз.'})
            # Rebuild the handshake with a fixed local address and no forwarded data.
            local = b'\0' + number(protocol) + pack(b'localhost') + (25566).to_bytes(2,'big') + b'\x02'
            with socket.create_connection(('127.0.0.1',25566), timeout=5) as paper:
                paper.sendall(pack(local)+pack(login))
                for s in (sock,paper):
                    s.settimeout(30)
                    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                while True:
                    readable, _, _ = select.select([sock,paper], [], [], 90)
                    if not readable:
                        return
                    for src in readable:
                        chunk = src.recv(65536)
                        if not chunk:
                            return
                        (paper if src is sock else sock).sendall(chunk)
        finally:
            with LOCK:
                game.peers.pop(name, None)
                game.active = time.monotonic()


class Proxy(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True
    slots = threading.BoundedSemaphore(48)

    def verify_request(self, request, client_address):
        return self.slots.acquire(False)

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()
