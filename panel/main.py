import gzip
import json
import assets
import addons
import profiles
import paintings
import re
import http.client
import os
import secrets
import shutil
import signal
import threading
import time
import voice
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, unquote

from store import GAME, ROOT, LOCK, digest, matches, write
from game import Game, CONFIGS, archives, find_archive
from proxy import Proxy, Gate
from lan import LAN, GAME_DOMAIN, PANEL_DOMAIN, LOCAL_HOSTS, LanPanel, LanProxy

sessions = {}
failures = {False: [], True: []}
local_key = secrets.token_hex(32)
done = threading.Event()


def action(d):
    op = d['op']
    name = d.get('name', '')
    store = game.store
    if op in ('invite','reset','remove','mute','unmute','ban','unban'):
        result = store.change(op, name, d.get('reason','')[:100])
        if op in ('remove','ban','reset'):
            game.disconnect(name)
        return result
    if op in ('pin', 'unpin'):
        if game.job or game.closing:
            raise ValueError('Дождись завершения текущей операции')
        if not (GAME / 'world/level.dat').is_file():
            raise ValueError('Сначала создай мир')
        store.event(game.atlas.change(d))
    elif op == 'color':
        if not store.member(name) or d['color'] not in profiles.PALETTE:
            raise ValueError('Проверь ник и цвет')
        store.member(name)['color'] = d['color']
        store.event('Цвет ника · ' + name)
    elif op == 'start':
        game.start()
    elif op == 'schedule':
        game.schedule(d['action'], d['delay'])
    elif op == 'cancel':
        game.cancel_plan(d['id'])
    elif op == 'bookmark':
        game.bookmark(name, d['title'])
    elif op in ('off','sleep','backup','restore','restart'):
        game.task(op, name)
    elif op == 'command':
        command = d['text'].strip().lstrip('/')
        if game.status() != 'online':
            raise ValueError('Сначала запусти сервер')
        if command.split(' ')[0].lower().split(':')[-1] in ('stop','reload','restart'):
            raise ValueError('Используй кнопки управления сервером')
        game.send(command)
        store.event('Консоль · ' + command[:160])
    elif op == 'rules':
        return game.rules.apply(game, d['world'], d['changes'])
    elif op == 'addon':
        addons.configure(store, name, d['enabled'])
    elif op in ('removeDisc', 'removePainting'):
        if game.delivery.pending:
            raise ValueError('Дождись выдачи предмета')
        library = game.discs if op == 'removeDisc' else game.paintings
        library.remove(d['id'])
    elif op == 'settings':
        if type(d['skins']) is not bool or d['difficulty'] not in ('peaceful','easy','normal','hard') or any(
                type(d[k]) != int or not a <= d[k] <= b for k,a,b in
                [('sleep',0,120), ('view',4,16), ('simulation',4,12), ('keep',2,14)]):
            raise ValueError('Проверь диапазоны значений')
        for k in ('view','simulation','sleep','difficulty','keep','skins'):
            game.cfg[k] = d[k]
        store.event('Обновлены настройки')
    elif op in ('read','write'):
        if name not in CONFIGS or not (GAME/name).is_file() or not (GAME/name).resolve().is_relative_to(GAME):
            raise ValueError('Файл недоступен')
        if op == 'read':
            return {'text': (GAME/name).read_text()}
        if game.proc or game.job:
            raise ValueError('Перед изменением файла выключи сервер')
        write((GAME/name).with_suffix('.yml.bak'), (GAME/name).read_text())
        write(GAME/name, d['text'])
        store.event('Изменён файл · ' + name)
    elif op == 'password':
        if not isinstance(d['password'], str) or len(d['password']) < 8:
            raise ValueError('Нужно не менее 8 знаков')
        write(ROOT/'admin.hash', digest(d['password']))
        (ROOT/'first-login.txt').unlink(missing_ok=True)
        sessions.clear()
    else:
        raise ValueError('Неизвестное действие')
    return {}


class HttpsPanel(ThreadingHTTPServer):
    """Only for the private Docker network shared with Caddy."""
    # Limit simultaneous requests independently of the LAN and Paper listeners.
    slots = threading.BoundedSemaphore(32)

    def verify_request(self, request, client_address):
        request.settimeout(20)
        return self.slots.acquire(False)

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


class Handler(BaseHTTPRequestHandler):
    @property
    def https(self):
        return isinstance(self.server, HttpsPanel)

    @property
    def session_name(self):
        return '__Host-chank' if self.https else 'chank'

    def session_key(self, token):
        # A session issued to an HTTP client must never work on the public site.
        return (self.https, token)

    def proper_proxy(self):
        return (not self.https or
                (self.headers.get_all('Host') == [PANEL_DOMAIN] and
                 self.headers.get_all('X-Forwarded-Proto') == ['https']))

    def log_message(self, *args):
        pass

    def send(self, data, status=200, mime='application/json', cookie=None, cache='no-store', csp=assets.POLICY):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False).encode()
        compress = mime == 'application/json' and len(data) >= 2048 and not self.server.internal
        self.send_response(status)
        if compress:
            self.send_header('Vary', 'Accept-Encoding')
            if 'gzip' in self.headers.get('Accept-Encoding', '').replace(' ', '').split(','):
                data = gzip.compress(data, compresslevel=2)
                self.send_header('Content-Encoding', 'gzip')
        self.send_header('Content-Type', mime + ('; charset=utf-8' if mime.startswith(('text/', 'application/')) else ''))
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', cache)
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', csp)
        if cookie is not None:
            attrs = '; HttpOnly; SameSite=Strict; Path=/'
            if self.https:
                attrs += '; Secure'
            if not cookie:
                attrs += '; Max-Age=0'
            self.send_header('Set-Cookie', self.session_name + '=' + cookie + attrs)
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(data)

    def session(self):
        try:
            cookies = SimpleCookie(self.headers.get('Cookie', ''))
        except CookieError:
            return None
        key = cookies[self.session_name].value if self.session_name in cookies else ''
        key = self.session_key(key)
        return key if sessions.get(key, 0) > time.time() else None

    def do_HEAD(self):
        self.do_GET()

    def download(self, name):
        # A concurrent rotation may unlink the archive after open. Stream the
        # original descriptor without holding up logins or Paper heartbeats.
        try:
            with LOCK:
                stream = find_archive(name).open('rb')
        except (ValueError, OSError):
            return self.send({'error': 'Архив не найден'}, 404)
        with stream:
            self.send_response(200)
            self.send_header('Content-Type', 'application/zip')
            self.send_header('Content-Length', str(os.fstat(stream.fileno()).st_size))
            self.send_header('Content-Disposition', "attachment; filename*=UTF-8''" + quote(name, safe=''))
            self.send_header('Cache-Control', 'private, no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.end_headers()
            if self.command != 'HEAD':
                try:
                    shutil.copyfileobj(stream, self.wfile, length=128 * 1024)
                except ConnectionError:
                    pass

    def audio(self, key, caimack=False):
        try:
            with LOCK:
                if caimack:
                    path = game.caimack.find(key).path
                else:
                    _, path = game.discs.find(key)
                stream = path.open('rb')
        except (ValueError, OSError):
            return self.send({'error': 'Пластинка не найдена'}, 404)
        with stream:
            size = os.fstat(stream.fileno()).st_size
            start, end = 0, size - 1
            match = re.fullmatch(r'bytes=([0-9]{0,18})-([0-9]{0,18})', self.headers.get('Range', ''))
            if match:
                first, last = match.groups()
                if first:
                    start = int(first)
                    if last:
                        end = min(end, int(last))
                else:
                    start = max(0, size - int(last or 0))
                if start > end:
                    self.send_response(416)
                    self.send_header('Content-Range', f'bytes */{size}')
                    self.end_headers()
                    return
            self.send_response(206 if match else 200)
            if match:
                self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
            left = end - start + 1
            self.send_header('Content-Length', str(left))
            self.send_header('Content-Type', 'audio/flac' if path.suffix.lower() == '.flac' else 'audio/mpeg')
            self.send_header('Accept-Ranges', 'bytes')
            self.send_header('Cache-Control', 'private, no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.end_headers()
            stream.seek(start)
            try:
                while self.command != 'HEAD' and left:
                    data = stream.read(min(left, 128 * 1024))
                    if not data:
                        break
                    self.wfile.write(data)
                    left -= len(data)
            except ConnectionError:
                pass

    def do_GET(self):
        if not self.proper_proxy():
            return self.send({}, 403)
        if self.server.internal:
            return self.send({},404)
        if not self.path.startswith('/api/'):
            asset = assets.lookup(self.path)
            return self.send(**asset) if asset else self.send({},404)
        if not self.session():
            if self.path == '/api/session':
                return self.send(None)
            return self.send({'error':'Нужен вход'},401)
        if self.path == '/api/completions':
            return self.send(game.completions())
        if self.path in ('/api/caimack', '/api/caimack?refresh=1'):
            return self.send(game.caimack.catalog(refresh='?' in self.path))
        if self.path.startswith('/api/caimack/audio/'):
            return self.audio(self.path.removeprefix('/api/caimack/audio/'), caimack=True)
        if self.path.startswith('/api/caimack/cover/'):
            try:
                image, mime = game.caimack.cover(self.path.removeprefix('/api/caimack/cover/'))
                return self.send(image, mime=mime)
            except (OSError, ValueError):
                return self.send({'error': 'Нет обложки'}, 404)
        if self.path == '/api/paintings':
            try:
                return self.send(game.paintings.gallery())
            except (OSError, ValueError):
                return self.send({'error': 'Не удалось прочитать галерею'}, 500)
        if self.path.startswith('/api/paintings/'):
            try:
                _, path = game.paintings.find(self.path.removeprefix('/api/paintings/'))
                return self.send(path.read_bytes(), mime='application/octet-stream')
            except (OSError, ValueError):
                return self.send({'error': 'Картина не найдена'}, 404)
        if self.path == '/api/discs':
            try:
                return self.send(list(game.discs.tracks().values())[::-1])
            except (OSError, ValueError):
                return self.send({'error': 'Не удалось прочитать коллекцию'}, 500)
        if self.path.startswith('/api/discs/'):
            return self.audio(self.path.removeprefix('/api/discs/'))
        if self.path.startswith('/api/backups/'):
            return self.download(unquote(self.path.removeprefix('/api/backups/')))
        if self.path == '/api/profiles' or self.path.startswith('/api/skin/'):
            with LOCK:
                members = {n: m.copy() for n, m in game.cfg['members'].items()}
                skins = game.cfg['skins']
                players = game.snapshot.get('players', [])
            if self.path == '/api/profiles':
                return self.send(profiles.profiles(members, skins, players))
            name, _, key = self.path.removeprefix('/api/skin/').partition('/')
            if skins and name in members:
                path = GAME / 'world/chank4' / (profiles.player_id(name) + '.json')
                skin = profiles.texture(name, profiles.read(path))
                if skin and skin['hash'] == key:
                    try:
                        return self.send(profiles.png(key), mime='image/png', cache='private, max-age=3600')
                    except (OSError, ValueError, http.client.HTTPException):
                        pass
            return self.send({},404)
        with LOCK:
            if self.path in ('/api/state', '/api/session'):
                data = game.state()
                if self.https:
                    data['gameAddress'] = GAME_DOMAIN
            elif self.path == '/api/rules':
                data = game.rules.view()
            elif self.path == '/api/map':
                data = game.atlas.tiles.copy()
            else:
                return self.send({},404)
        self.send(data)

    def internal(self, d):
        key = self.headers.get('Authorization','')
        if secrets.compare_digest(key,local_key):
            if self.path == '/check':
                return self.send({'message': 'Chank 4 · ' + game.status()})
            if self.path in ('/wake', '/sleep'):
                with LOCK:
                    if self.path == '/wake':
                        if game.status() != 'sleep':
                            raise ValueError('Мир не спит')
                        game.start()
                    else:
                        game.task('sleep')
                    return self.send({'message': 'Chank 4 · ' + game.status()})
            if self.path == '/backup':
                before = set(archives())
                game.task('backup')
                while game.job:
                    time.sleep(.25)
                created = set(archives())-before
                if not created:
                    raise ValueError('Нет новой резервной копии')
                return self.send({'message':next(iter(created)).name})
        if not secrets.compare_digest(key, game.token):
            return self.send({},403)
        if self.path == '/heartbeat':
            return self.send(game.heartbeat_data(d))
        if self.path == '/access':
            with LOCK:
                return self.send({'allowed':game.store.allowed(d['name']),
                                  'pending':game.store.member(d['name']).get('pending',True)})
        if self.path == '/login':
            return self.send({'ok':game.store.authenticate(d['name'],d['password'],d['code'])})
        self.send({},404)

    def do_POST(self):
        if not self.proper_proxy():
            return self.send({}, 403)
        try:
            length = int(self.headers.get('Content-Length',0))
            upload = not self.server.internal and self.path == '/api/discs'
            painting = not self.server.internal and self.path == '/api/paintings'
            if not upload and not 0 < length <= (paintings.MAX_BYTES if painting else 511999):
                raise ValueError('Неверный размер')
            if self.server.internal:
                return self.internal(json.loads(self.rfile.read(length)))
            scheme = 'https://' if self.https else 'http://'
            mime = 'audio/mpeg' if upload else 'application/octet-stream' if painting else 'application/json'
            if (self.headers.get_content_type() != mime or
                self.headers.get('Host') not in self.server.allowed_hosts or
                self.headers.get_all('Origin') != [scheme + self.headers.get('Host', '')]):
                return self.send({},403)
            if self.path != '/api/login' and not self.session():
                return self.send({'error':'Нужен вход'},401)
            if painting:
                self.connection.settimeout(30)
                data = self.rfile.read(length)
                if len(data) != length:
                    raise ValueError('Загрузка прервана')
                return self.send(game.paintings.add(data, unquote(self.headers.get('X-Title', ''), errors='strict'),
                                                    self.session))
            if upload:
                self.connection.settimeout(30)
                return self.send(game.discs.upload(self.rfile, length,
                    unquote(self.headers.get('X-Title', ''), errors='strict'),
                    unquote(self.headers.get('X-Artist', ''), errors='strict'), self.session))
            d = json.loads(self.rfile.read(length))
            with LOCK:
                if self.path == '/api/login':
                    now = time.time()
                    recent = failures[self.https]
                    recent[:] = [x for x in recent if now-x < 60]
                    if len(recent) >= 8:
                        return self.send({'error':'Подожди минуту'},429)
                    password = d.get('password')
                    if not isinstance(password, str) or not matches(password, (ROOT/'admin.hash').read_text()):
                        recent.append(now)
                        return self.send({'error':'Неверный пароль'},401)
                    token = secrets.token_urlsafe(32)
                    sessions.clear()
                    sessions[self.session_key(token)] = now + 12*3600
                    return self.send({}, cookie=token)
                key = self.session()
                if not key:
                    return self.send({'error':'Нужен вход'},401)
                if self.path == '/api/logout':
                    sessions.pop(key,None)
                    return self.send({},cookie='')
                if self.path == '/api/action':
                    return self.send(action(d))
            if self.path == '/api/verify':
                return self.send(game.inspect(d['name']))
            if self.path == '/api/caimack/import':
                return self.send(game.caimack.import_track(game.discs, d, self.session))
            if self.path in ('/api/discs/give', '/api/paintings/give'):
                game.delivery.give(game, 'disc' if self.path == '/api/discs/give' else 'painting', d['id'], d['name'])
                return self.send({})
            self.send({},404)
        except (ValueError, KeyError, TypeError, AttributeError, OSError, RecursionError) as exc:
            self.send({'error':str(exc)},400)


def serve(server, internal=False):
    server.internal = internal
    server.allowed_hosts = (f'{LAN.ip}:8414',) if isinstance(server, LanPanel) else LOCAL_HOSTS
    if isinstance(server, HttpsPanel):
        server.allowed_hosts = (PANEL_DOMAIN,)
    server.game = game
    threading.Thread(target=server.serve_forever, daemon=True).start()


if __name__ == '__main__':
    os.umask(0o077)
    game = Game()
    write(ROOT/'local.key',local_key)
    if not (ROOT/'admin.hash').exists():
        password = secrets.token_urlsafe(18)
        write(ROOT/'first-login.txt', password+'\n')
        write(ROOT/'admin.hash',digest(password))
        del password
    signal.signal(signal.SIGTERM, lambda *_: done.set())
    signal.signal(signal.SIGINT, lambda *_: done.set())
    serve(ThreadingHTTPServer(('127.0.0.1',8766),Handler),True)
    serve(Proxy(('0.0.0.0',25565),Gate))
    serve(ThreadingHTTPServer(('0.0.0.0',8414),Handler))
    if PANEL_DOMAIN:
        serve(HttpsPanel(('0.0.0.0',8416),Handler))
    if LAN:
        serve(LanPanel(('0.0.0.0',8415),Handler))
    if GAME_DOMAIN:
        serve(Proxy(('0.0.0.0',965),Gate))
    elif LAN:
        serve(LanProxy(('0.0.0.0',25567),Gate))
    voice.start(game, done)
    threading.Thread(target=game.tick,daemon=True).start()
    if game.cfg['mode'] == 'running' or (not game.store.path.exists() and os.getenv('EULA') == 'true'):
        game.start()
    done.wait()
    with LOCK:
        game.closing = True
        stopping = game.proc if not game.job else None
    if stopping:
        game.request_stop(stopping)
    while game.proc or game.job:
        time.sleep(.2)
