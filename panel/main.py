import gzip
import json
import assets
import configuration
import addons
import motd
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
from http.server import BaseHTTPRequestHandler
from urllib.parse import quote, unquote

from store import GAME, ROOT, LOCK, digest, matches, write
from game import Game, archives, find_archive
from proxy import Proxy, Gate
from lan import LAN, GAME_PORT, GAME_DOMAIN, PANEL_DOMAIN, LOCAL_HOSTS, HttpPanel, LanPanel, LanProxy

sessions = {}
failures = {False: [], True: []}
login_slots = {False: threading.Lock(), True: threading.Lock()}
local_key = secrets.token_hex(32)
done = threading.Event()
SESSION_VIEWS = {'/api/session?view=' + v: v for v in ('compact', 'home', 'console', 'moderation')}


def action(d):
    op = d['op']
    if game.closing:
        raise ValueError('Панель останавливается')
    if game.job == 'switching':
        raise ValueError('Дождись завершения смены версии')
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
    elif op == 'generation':
        game.generation.control(game, d)
    elif op == 'paper':
        game.paper.command(game, d)
    elif op == 'motd':
        if game.closing or game.job or game.status() in ('starting', 'stale'):
            raise ValueError('Дождись готовности сервера')
        config = motd.validate(d['config'])
        if d.get('previous') != game.cfg.get('motd', motd.DEFAULT):
            raise ValueError('Описание изменено в другой вкладке. Скопируй правки и сбрось черновик')
        motd.install(GAME / 'plugins', config)
        game.cfg['motd'] = config
        store.event('Обновлено описание сервера')
        if game.status() == 'online' and 'MiniMOTD' in game.snapshot.get('enabledPlugins', {}):
            game.send('minimotd reload')
    elif op == 'schedule':
        game.schedule(d['action'], d['delay'])
    elif op == 'cancel':
        game.cancel_plan(d['id'])
    elif op == 'bookmark':
        game.bookmark(name, d['title'])
    elif op in ('off','sleep','backup','restore','restart'):
        game.task(op, name)
    elif op == 'command':
        command = d['text'].strip().lstrip('/').strip()
        if game.status() != 'online':
            raise ValueError('Сначала запусти сервер')
        if not command or command.split()[0].lower().split(':')[-1] in ('stop','reload','restart','chunky','minimotd'):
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
        if op == 'read':
            return configuration.read(GAME, name)
        if game.proc or game.job:
            raise ValueError('Перед изменением файла выключи сервер')
        result = configuration.save(GAME, name, d['text'], d.get('revision'))
        store.event('Изменён файл · ' + name)
        return result
    elif op == 'password':
        if not isinstance(d['password'], str) or len(d['password']) < 8:
            raise ValueError('Нужно не менее 8 знаков')
        write(ROOT/'admin.hash', digest(d['password']))
        (ROOT/'first-login.txt').unlink(missing_ok=True)
        sessions.clear()
    else:
        raise ValueError('Неизвестное действие')
    return {}


class HttpsPanel(HttpPanel):
    """Only for the private Docker network shared with Caddy."""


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
        public_text = mime.startswith('text/') or mime in ('application/javascript', 'image/svg+xml')
        compress = (public_text or mime == 'application/json') and len(data) >= 2048 and not self.server.internal
        self.send_response(status)
        if compress:
            self.send_header('Vary', 'Accept-Encoding')
            if 'gzip' in self.headers.get('Accept-Encoding', '').lower().replace(' ', '').split(','):
                data = assets.compressed(data) if public_text else gzip.compress(data, compresslevel=2)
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

    def sign_in(self, password):
        # Bound scrypt memory and serialize attempts per listener. Slow password
        # checks must not delay the game heartbeat or hold LOCK while sending.
        with login_slots[self.https]:
            now = time.time()
            recent = failures[self.https]
            recent[:] = [x for x in recent if now-x < 60]
            if len(recent) >= 8:
                return dict(data={'error':'Подожди минуту'}, status=429)
            path = ROOT/'admin.hash'
            encoded = path.read_text()
            ok = isinstance(password, str) and matches(password, encoded)
            with LOCK:
                if not ok or encoded != path.read_text():
                    recent.append(now)
                    return dict(data={'error':'Неверный пароль'}, status=401)
                token = secrets.token_urlsafe(32)
                sessions.clear()
                sessions[self.session_key(token)] = now + 12*3600
                return dict(data={}, cookie=token)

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
            if self.path == '/api/session' or self.path in SESSION_VIEWS:
                return self.send(None)
            return self.send({'error':'Нужен вход'},401)
        if self.path == '/api/completions':
            return self.send(game.completions())
        if self.path == '/api/paper':
            return self.send(game.paper.view(game, archives()))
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
            if self.path in ('/api/state', '/api/session') or self.path in SESSION_VIEWS:
                data = game.state(SESSION_VIEWS[self.path]) if self.path in SESSION_VIEWS else game.state()
                if self.https:
                    data['gameAddress'] = GAME_DOMAIN
                else:
                    data['gamePort'] = GAME_PORT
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
                    status = game.status()
                return self.send({'message': 'Chank 4 · ' + status})
            if self.path == '/backup':
                before = set(archives())
                game.task('backup')
                while game.job:
                    time.sleep(.25)
                created = set(archives())-before
                if not created:
                    raise ValueError('Нет новой резервной копии')
                return self.send({'message':next(iter(created)).name})
        with LOCK:
            allowed = secrets.compare_digest(key, game.token)
            if allowed and self.path == '/heartbeat':
                result = game.heartbeat_data(d)
            elif allowed and self.path == '/access':
                result = {'allowed':game.store.allowed(d['name']),
                          'pending':game.store.member(d['name']).get('pending',True)}
            else:
                result = None
        if not allowed:
            return self.send({},403)
        if result is not None:
            return self.send(result)
        if self.path == '/login':
            ok = game.store.authenticate(d['name'], d['password'], d['code'],
                                         active=lambda: secrets.compare_digest(key, game.token))
            return self.send({'ok':ok})
        self.send({},404)

    def read_json(self, length):
        body = self.rfile.read(length)
        if len(body) != length:
            raise ValueError('Получено неполное сообщение')
        data = json.loads(body)
        if not isinstance(data, dict):
            raise ValueError('Ожидается объект JSON')
        return data

    def reject_post(self, status, message=None):
        # Closing with unread bytes can reset TCP before a Windows client gets
        # the 4xx. Send the denial first, then discard at most one small buffer.
        self.close_connection = True
        self.send({'error': message} if message else {}, status)
        self.connection.settimeout(.1)
        try:
            self.rfile.read1(64 * 1024)
        except OSError:
            pass

    def do_POST(self):
        try:
            if not self.proper_proxy():
                return self.reject_post(403)
            lengths = self.headers.get_all('Content-Length', [])
            if (self.headers.get_all('Transfer-Encoding') or len(lengths) != 1
                    or not re.fullmatch('[0-9]{1,9}', lengths[0])):
                return self.reject_post(400, 'Неверный размер сообщения')
            length = int(lengths[0])
            upload = not self.server.internal and self.path == '/api/discs'
            painting = not self.server.internal and self.path == '/api/paintings'
            if not upload and not 0 < length <= (paintings.MAX_BYTES if painting else 511999):
                return self.reject_post(400, 'Неверный размер')
            if self.server.internal:
                return self.internal(self.read_json(length))
            scheme = 'https://' if self.https else 'http://'
            mime = 'audio/mpeg' if upload else 'application/octet-stream' if painting else 'application/json'
            if (len(self.headers.get_all('Content-Type', [])) != 1 or self.headers.get_content_type() != mime or
                len(self.headers.get_all('Host', [])) != 1 or
                self.headers.get('Host') not in self.server.allowed_hosts or
                self.headers.get_all('Origin') != [scheme + self.headers.get('Host', '')]):
                return self.reject_post(403)
            if self.path == '/api/lolymc/skin':
                # No admin cookies, passwords, arbitrary URLs or console commands.
                auth = self.headers.get_all('Authorization', [])
                if not self.https or len(auth) != 1 or length > 512 or 'Cookie' in self.headers:
                    return self.reject_post(403)
                body = self.read_json(length)
                with LOCK:
                    queued = game.skin_links.submit(game, auth[0], body)
                return self.send({'queued': queued}, 202 if queued else 403)
            if self.path != '/api/login' and not self.session():
                return self.reject_post(401, 'Нужен вход')
            if painting:
                if game.job == 'switching':
                    raise ValueError('Дождись завершения смены версии')
                self.connection.settimeout(30)
                data = self.rfile.read(length)
                if len(data) != length:
                    raise ValueError('Загрузка прервана')
                return self.send(game.paintings.add(data, unquote(self.headers.get('X-Title', ''), errors='strict'),
                                                    lambda: self.session() and game.job != 'switching'))
            if upload:
                self.connection.settimeout(30)
                return self.send(game.discs.upload(self.rfile, length,
                    unquote(self.headers.get('X-Title', ''), errors='strict'),
                    unquote(self.headers.get('X-Artist', ''), errors='strict'), self.session))
            d = self.read_json(length)
            if self.path == '/api/login':
                return self.send(**self.sign_in(d.get('password')))
            with LOCK:
                key = self.session()
                if key and self.path == '/api/logout':
                    sessions.pop(key, None)
                if key and self.path == '/api/action':
                    result = action(d)
            if not key:
                return self.send({'error':'Нужен вход'},401)
            if self.path == '/api/logout':
                return self.send({},cookie='')
            if self.path == '/api/action':
                return self.send(result)
            if self.path == '/api/verify':
                return self.send(game.inspect(d['name']))
            if self.path == '/api/caimack/import':
                return self.send(game.caimack.import_track(game.discs, d, self.session))
            if self.path in ('/api/discs/give', '/api/paintings/give'):
                game.delivery.give(game, 'disc' if self.path == '/api/discs/give' else 'painting', d['id'], d['name'])
                return self.send({})
            self.send({},404)
        except (TimeoutError, ConnectionError):
            self.close_connection = True
        except (KeyError, TypeError, AttributeError, RecursionError, UnicodeError, json.JSONDecodeError):
            self.reject_post(400, 'Проверь поля запроса')
        except ValueError as exc:
            self.reject_post(400, str(exc))
        except OSError as exc:
            print('Panel I/O:', exc)
            self.reject_post(500, 'Операция недоступна. Проверь хранилище и журнал сервера')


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
    serve(HttpPanel(('127.0.0.1',8766),Handler),True)
    serve(Proxy(('0.0.0.0',25565),Gate))
    serve(HttpPanel(('0.0.0.0',8414),Handler))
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
        try:
            game.start()
        except (OSError, ValueError) as exc:
            game.fault = str(exc)
            game.cfg['mode'] = 'off'
            game.store.event('Запуск заблокирован · ' + game.fault)
    done.wait()
    game.shutdown()
