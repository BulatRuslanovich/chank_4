"""A status ping never starts Paper. Only an allowlisted Login Start may wake it."""
from io import BytesIO
from base64 import b64encode
from pathlib import Path
import json
import select
import socket
import socketserver
import threading
import time
from store import LOCK, NAME

GAME_VERSION = '26.3'
PROTOCOL = 777
ICON = 'data:image/png;base64,' + b64encode(Path(__file__).with_name('server-icon.png').read_bytes()).decode()


def listing(status, online):
    detail = {'sleep': 'Спит • подключись для запуска', 'online': 'Мир открыт • заходи в игру',
              'starting': 'Идёт загрузка мира', 'backup': 'Сохранение мира',
              'stopping': 'Остановка мира'}.get(status, 'Мир недоступен')
    return {'version': {'name': GAME_VERSION, 'protocol': PROTOCOL},
            'players': {'max': 10, 'online': online}, 'favicon': ICON,
            'description': {'text': '◆  Chank 4', 'color': '#92efb4', 'bold': True, 'extra': [
                {'text': '   •   Выживание   /   ' + GAME_VERSION + '\n', 'color': '#e3ecf7', 'bold': False},
                {'text': detail, 'color': '#a6b6c8', 'bold': False}]}}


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
                reply(sock, listing(state, online))
                ping = packet(stream)
                if len(ping) == 9 and ping[0] == 1:
                    sock.sendall(pack(ping))
                return
            if intent != 2 or protocol != PROTOCOL:
                return reply(sock, {'text':f'Chank 4 • Нужна Java {GAME_VERSION}'})
            login = packet(stream)
            data = BytesIO(login)
            if integer(data) != 0:
                return
            name = packet(data).decode('ascii')
            if not NAME.fullmatch(name) or len(data.read()) != 16:
                return
        with LOCK:
            if not game.store.allowed(name):
                return reply(sock, {'text':'Chank 4 • Нет доступа. Проверь ник и срок приглашения.'})
            if game.status() == 'sleep':
                game.start()
            if game.status() not in ('online','starting') or name in game.peers:
                return reply(sock, {'text':'Сервер или ник занят. Попробуй позже.'})
            game.peers[name] = sock
            game.active = time.monotonic()
        try:
            for _ in range(195):
                if game.status() != 'starting':
                    break
                time.sleep(.2)
            with LOCK:
                if game.status() != 'online' or not game.store.allowed(name):
                    return reply(sock, {'text':'Chank 4 • Мир загружается. Подключись ещё раз.'})
            # Rebuild the handshake with a fixed local address and no forwarded data.
            local = b'\0' + number(PROTOCOL) + pack(b'localhost') + (25566).to_bytes(2,'big') + b'\x02'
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
