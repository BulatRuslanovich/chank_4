"""Paper lifecycle, policy, console, and cold world backups."""
from collections import deque
import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
import zipfile
from pathlib import Path

from atlas import Atlas
from discs import Discs
from paintings import Paintings
from delivery import Delivery
from caimack import Library
from maintenance import Plan, notice
from rules import WorldRules
from rulebook import RULES
import addons
import worldzip
from worldzip import WORLDS
from proxy import GAME_VERSION
from profiles import color
from store import APP, GAME, LOCK, ROOT, Store, write

BACKUPS = ROOT / 'backups'
CONFIGS = ('bukkit.yml', 'spigot.yml', 'config/paper-global.yml', 'config/paper-world-defaults.yml',
           'plugins/SkinsRestorer/config.yml')
VERSIONS = APP / 'versions.json'


def archives():
    with LOCK:
        files = (p for p in BACKUPS.glob('world-*.zip') if not p.is_symlink() and p.is_file())
        return sorted(files, key=lambda p: p.stat().st_mtime_ns, reverse=True)


def find_archive(name):
    source = next((p for p in archives() if p.name == name), None)
    if not source:
        raise ValueError('Архив не найден')
    return source


def backup(keep, protect=None, *, saved=(), progress=None):
    if not (GAME / 'world/level.dat').is_file():
        raise ValueError('Мир ещё не создан')
    if progress:
        progress('Сохранение файлов мира')
    target = BACKUPS / ('world-' + time.strftime('%Y%m%d-%H%M%S-') + str(time.time_ns())[-9:] + '.zip')
    tmp = target.with_suffix('.tmp')
    try:
        with zipfile.ZipFile(tmp, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=1) as z:
            for world in WORLDS:
                for p in (GAME / world).rglob('*'):
                    if p.is_file() and not p.is_symlink() and p.name != 'session.lock':
                        z.write(p, p.relative_to(GAME))
        if progress:
            progress('Проверка новой копии')
        worldzip.check(tmp)
        with LOCK:
            tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)
    reserved = {target}
    if protect is not None and protect.name not in saved:
        reserved.add(protect)
    removable = [p for p in archives() if p not in reserved and p.name not in saved]
    for p in removable[max(0, keep-len(reserved)):]:
        with LOCK:
            p.unlink()
    return target.name


def restore(name, keep, *, saved=(), progress=None):
    source = find_archive(name)
    stage = ROOT / 'restore'
    if stage.exists():
        raise ValueError('Осталась незаконченная операция восстановления')
    old = stage / 'previous'
    with zipfile.ZipFile(source) as z:
        report = worldzip.verify(z)
        if report['size'] * 2 > shutil.disk_usage(ROOT).free:
            raise ValueError('Недостаточно места для восстановления')
        backup(keep, source, saved=saved, progress=progress)
        if report['size'] > shutil.disk_usage(ROOT).free:
            raise ValueError('После создания копии не хватает места для распаковки')
        if progress:
            progress('Распаковка и восстановление мира')
        try:
            z.extractall(stage)
        except Exception:
            shutil.rmtree(stage, ignore_errors=True)
            raise
    old.mkdir()
    moved = []
    try:
        for w in WORLDS:
            if (GAME / w).exists():
                (GAME / w).rename(old / w)
            moved.append(w)
            if (stage / w).exists():
                (stage / w).rename(GAME / w)
    except Exception:
        for w in moved:
            if (GAME / w).exists():
                (GAME / w).rename(stage / w)
            if (old / w).exists():
                (old / w).rename(GAME / w)
        raise
    shutil.rmtree(stage)


class Game:
    def __init__(self):
        GAME.mkdir(exist_ok=True)
        BACKUPS.mkdir(exist_ok=True)
        self.store = Store(ROOT / 'panel.json')
        self.discs = Discs(GAME / 'plugins/CustomDiscs', self.store)
        self.paintings = Paintings(GAME / 'plugins/Chank/paintings', self.store)
        self.delivery = Delivery()
        self.caimack = Library()
        self.cfg = self.store.data
        self.token = secrets.token_hex(32)
        self.proc = None
        self.ready = threading.Event()
        self.catalog = GAME / 'plugins/Chank/commands.json'
        self.launched = {}
        self.heartbeat = self.started = self.active = 0
        self.snapshot = {}
        self.log = deque(maxlen=200)
        self.history = deque(maxlen=120)
        self.atlas = Atlas(GAME / 'world', ROOT / 'map.json')
        self.rules = WorldRules(GAME / 'world')
        self.closing = False
        self.job = ''
        self.phase = ''
        self.plan = None
        self.inspecting = threading.Lock()
        self.peers = {}
        self.versions = json.loads(VERSIONS.read_text()) if VERSIONS.exists() else {}
        self.versions['Minecraft'] = GAME_VERSION
        self.fault = ''

    def status(self):
        if self.job:
            return self.job
        if self.proc:
            if not self.heartbeat:
                return 'starting'
            return 'online' if time.monotonic() - self.heartbeat < 12 else 'stale'
        return 'error' if self.fault else self.cfg['mode']

    def prepare(self):
        if os.getenv('EULA') != 'true':
            raise ValueError('Требуется принятие Minecraft EULA')
        if (ROOT / 'restore').exists():
            raise ValueError('Проверьте незавершённое восстановление')
        plugins = GAME / 'plugins'
        plugins.mkdir(exist_ok=True)
        (GAME / 'cache').mkdir(exist_ok=True)
        self.launched = addons.selection(self.cfg)
        addons.install(plugins, self.launched)
        shutil.copyfile(APP / 'Chank.jar', plugins / 'Chank.jar')
        if self.cfg['skins']:
            shutil.copyfile(APP / 'SkinsRestorer.jar', plugins / 'SkinsRestorer.jar')
        else:
            (plugins / 'SkinsRestorer.jar').unlink(missing_ok=True)
        write(GAME / 'eula.txt', 'eula=true\n')
        props = {
            'motd': 'Chank 4', 'server-ip': '127.0.0.1', 'server-port': 25566,
            # Chank checks membership before waking Paper and again during the login dialog.
            'white-list': 'false',
            'online-mode': 'false', 'enforce-secure-profile': 'false',
            'enable-rcon': 'false', 'enable-query': 'false', 'max-players': 10,
            'level-name': 'world', 'gamemode': 'survival', 'spawn-protection': 0,
            'difficulty': self.cfg['difficulty'], 'view-distance': self.cfg['view'],
            'simulation-distance': self.cfg['simulation'],
            'pause-when-empty-seconds': -1, 'allow-flight': 'false',
        }
        write(GAME / 'server.properties', ''.join(f'{k}={v}\n' for k,v in props.items()))

    def start(self):
        with LOCK:
            if self.proc or self.job or self.closing:
                raise ValueError('Сервер уже запущен или занят')
            self.prepare()
            self.fault = ''
            self.token = secrets.token_hex(32)
            self.ready.clear()
            p = self.proc = subprocess.Popen(
                ['java', '-Xms768M', '-Xmx4G', '-XX:ActiveProcessorCount=4',
                 '-Dorg.sqlite.tmpdir=' + str(GAME / 'cache'),
                 '-Duser.home=/state', '-Dterminal.jline=false', '-Dterminal.ansi=false',
                 '-jar', str(APP / 'paper.jar'), 'nogui'], cwd=GAME,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, errors='replace', env=dict(os.environ, CHANK_TOKEN=self.token))
            self.started = self.active = time.monotonic()
            self.cfg['mode'] = 'running'
            self.store.event('Запуск Paper')
            threading.Thread(target=self.monitor, args=(p,), daemon=True).start()

    def monitor(self, p):
        for line in p.stdout:
            line = re.sub(r'\x1b\[[0-9;]*m', '', line.rstrip())
            self.log.append(line[:1200])
            print(line)
        code = p.wait()
        with LOCK:
            self.proc = None
            self.ready.set()
            self.rules.reload()
            self.snapshot = {}
            if self.atlas.dirty and not self.atlas.error:
                try:
                    self.atlas.save()
                except OSError as exc:
                    print('Atlas:', exc)
            self.heartbeat = 0
            if self.plan:
                self.cancel_plan(self.plan.id, 'Paper остановлен')
            self.token = secrets.token_hex(32)
            if not self.job and not self.closing:
                self.cfg['mode'] = 'off'
                self.fault = f'Paper завершился с кодом {code}. Проверь консоль.'
                self.store.event(self.fault)

    def send(self, line):
        if not self.proc or not line or len(line) > 512 or any(ord(c)<32 for c in line):
            raise ValueError('Команда недоступна')
        self.proc.stdin.write(line + '\n')
        self.proc.stdin.flush()

    def disconnect(self, name):
        peer = self.peers.get(name)
        if peer:
            try:
                peer.shutdown(2)
            except OSError:
                pass

    def heartbeat_data(self, data):
        with LOCK:
            self.heartbeat = time.monotonic()
            self.ready.set()
            if data['players']:
                self.active = self.heartbeat
            self.rules.update(data.pop('rules', {}))
            tiles = data.pop('tiles')
            try:
                self.atlas.update(tiles, dict(x=data['spawnX'], z=data['spawnZ']))
            except OSError as exc:
                print('Atlas:', exc)
            delivery = self.delivery.exchange(data.pop('receipt', None))
            self.snapshot = data
            members = self.cfg['members']
            return {'delivery': delivery, 'pins': [p for p in self.atlas.pins.values() if p['shared']],
                    'colors': {n: color(n, m) for n, m in members.items()},
                    'muted': [n for n in members if members[n]['muted']],
                    'allow': {n: True for n in members if self.store.allowed(n) and not members[n]['pending']}}

    def inspect(self, name):
        if not self.inspecting.acquire(blocking=False):
            raise ValueError('Дождись завершения проверки архива')
        try:
            # Only opening the file needs to be synchronized with rotation, not decompression.
            with LOCK:
                stream = find_archive(name).open('rb')
            with stream:
                return worldzip.check(stream)
        finally:
            self.inspecting.release()

    def bookmark(self, name, title):
        with LOCK:
            if self.job or self.closing:
                raise ValueError('Дождись завершения текущей операции')
            find_archive(name)
            if not isinstance(title, str) or len(title) > 60 or not title.isprintable() or title.isspace():
                raise ValueError('Название должно занимать одну строку до 60 символов')
            saved = self.cfg.get('savedBackups', {}).copy()
            if title:
                saved[name] = title.strip()
                event = 'Закреплена копия · ' + saved[name]
            else:
                if name not in saved:
                    raise ValueError('Копия уже откреплена')
                event = 'Откреплена копия · ' + saved.pop(name)
            self.cfg['savedBackups'] = saved
            self.store.event(event)

    def schedule(self, action, delay):
        with LOCK:
            if self.plan or self.closing or self.status() != 'online':
                raise ValueError('Сервер занят или не в сети')
            plan = Plan(action, delay)
            plan.advance(plan.started, self.snapshot.get('players', []), self.peers, self.active, self.send)
            self.store.event(plan.title + (f' через {delay // 60} мин' if delay else ' после выхода игроков'))
            self.plan = plan

    def cancel_plan(self, plan_id, reason=''):
        with LOCK:
            if not self.plan or self.plan.id != plan_id:
                raise ValueError('Задача уже выполнена или изменилась')
            plan, self.plan = self.plan, None
            text = 'Отменено · ' + plan.title
            self.store.event(text + (' · ' + reason if reason else ''))
            if plan.delay and self.status() == 'online' and self.snapshot.get('players'):
                try:
                    notice(self.send, text)
                except (OSError, ValueError):
                    pass

    def occupied(self):
        return bool(self.peers or self.snapshot.get('players'))

    def advance_plan(self, now):
        # Called with LOCK held, including the final occupancy test and job reservation.
        plan = self.plan
        if self.closing or self.status() != 'online':
            self.cancel_plan(plan.id, 'Нет связи с Paper')
            return
        ready = plan.advance(now, self.snapshot.get('players', []), self.peers, self.active, self.send)
        if ready and not self.rules.busy:
            self.plan = None
            self.task(plan.action)

    def progress(self, text):
        with LOCK:
            self.phase = text

    def task(self, action, archive=''):
        with LOCK:
            if self.plan:
                raise ValueError('Сначала отмени запланированную задачу')
            if self.job or self.closing or self.rules.busy or (action in ('backup','restart') and self.status() == 'starting'):
                raise ValueError('Подожди завершения текущей операции')
            if action == 'restore' and self.proc:
                raise ValueError('Сначала выключи сервер')
            if action == 'sleep' and (self.occupied() or self.status() != 'online'):
                raise ValueError('Есть подключения или сервер занят')
            self.fault = ''
            self.job = 'backup' if action in ('backup','restore') else 'stopping'
            self.phase = 'Остановка Paper' if self.proc else 'Подготовка'
            if action == 'restore':
                self.phase = 'Проверка выбранного архива'
            threading.Thread(target=self.operate, args=(action,archive), daemon=True).start()

    def request_stop(self, p):
        # Paper can reject a queued console command before its world is loaded.
        self.ready.wait(75)
        with LOCK:
            if self.proc is p and p.poll() is None:
                self.send('stop')

    def operate(self, action, archive):
        resume = False
        try:
            with LOCK:
                p = self.proc
                resume = action == 'restart' or (action == 'backup' and bool(p))
                if action in ('sleep','off'):
                    self.cfg['mode'] = action
                    self.fault = ''
                    self.store.event('Сон' if action == 'sleep' else 'Остановка')
            if p:
                self.request_stop(p)
                p.wait(100)
                while self.proc is p:
                    time.sleep(.05)
                if p.returncode != 0:
                    raise ValueError('Paper завершился аварийно')
            copies = archives()
            due = not copies or time.time()-copies[0].stat().st_mtime > 86400
            if action == 'restore':
                restore(archive, self.cfg['keep'], saved=self.cfg.get('savedBackups', {}), progress=self.progress)
                atlas = Atlas(GAME / 'world')
                with LOCK:
                    self.atlas = atlas
                    self.rules.reload()
                    self.store.event('Восстановление · ' + archive)
            elif action == 'backup' or (p and due and action in ('sleep', 'off')):
                name = backup(self.cfg['keep'], saved=self.cfg.get('savedBackups', {}), progress=self.progress)
                with LOCK:
                    self.store.event('Создана копия · ' + name)
        except Exception as exc:
            with LOCK:
                self.fault = str(exc)
                self.store.event('Ошибка · ' + self.fault)
        finally:
            with LOCK:
                self.job = ''
                self.phase = ''
                if resume and not self.closing and not self.proc:
                    fault = self.fault
                    try:
                        self.start()
                        self.fault = fault
                    except (OSError, ValueError) as exc:
                        self.cfg['mode'] = 'off'
                        self.fault = 'Ошибка повторного запуска · ' + str(exc)
                        self.store.event(self.fault)

    def command_revision(self):
        try:
            return str(self.catalog.stat().st_mtime_ns)
        except OSError:
            return ''

    def completions(self):
        """Read Paper's last atomic snapshot on demand, even while the world sleeps."""
        try:
            data = json.loads(self.catalog.read_text())
            nodes = data['nodes']
            if not isinstance(nodes, list) or not nodes or nodes[0]['name'] != '':
                raise ValueError('Missing command root')
            for node in nodes:
                if not isinstance(node['name'], str) or not isinstance(node.get('next', []), list):
                    raise ValueError('Invalid command node')
                for target in node.get('next', []) + [node.get('redirect', 0)]:
                    if type(target) is not int or not 0 <= target < len(nodes):
                        raise ValueError('Invalid command reference')
            for key, values in data.items():
                if key != 'nodes' and (not isinstance(values, list) or not all(isinstance(v, str) for v in values)):
                    raise ValueError('Invalid command registry')
        except (OSError, ValueError, TypeError, KeyError):
            data = {}
        data['rules'] = {key: [rule.title, rule.default] for key, rule in RULES.items()}
        return data

    def state(self):
        now = time.monotonic()
        disk = shutil.disk_usage(ROOT)
        copies = []
        for path in archives():
            stat = path.stat()
            copies.append([path.name, stat.st_size, int(stat.st_mtime)])
        online = {p['name'] for p in self.snapshot.get('players', [])}
        return dict(self.store.public(), atlas=self.atlas.summary(), disk=dict(free=disk.free, total=disk.total),
                    addons={name: dict(enabled=enabled, version=addons.CATALOG[name]['version'],
                                       launched=self.launched.get(name) if self.proc else None)
                            for name, enabled in addons.selection(self.cfg).items()},
                    status=self.status(), fault=self.fault, rulesRevision=self.rules.revision,
                    plan=self.plan.view(now) if self.plan else None, phase=self.phase,
                    connecting=len(self.peers.keys() - online),
                    commandRevision=self.command_revision(),
                    log=list(self.log), history=list(self.history), versions=self.versions,
                    files=[f for f in CONFIGS if (GAME/f).is_file()],
                    uptime=int(now-self.started) if self.proc else 0,
                    idle=int(now-self.active) if self.proc else 0,
                    backups=copies,
                    **self.snapshot)

    def tick(self):
        last = None
        next_backup = 0
        while not self.closing:
            time.sleep(2)
            try:
                with LOCK:
                    now = time.monotonic()
                    cpu = ram = 0
                    if self.proc:
                        stats = Path(f'/proc/{self.proc.pid}/stat').read_text().split()
                        seconds = (int(stats[13])+int(stats[14])) / os.sysconf('SC_CLK_TCK')
                        if last and last[0] == self.proc.pid:
                            cpu = max(0, round(100*(seconds-last[1])/(now-last[2])/4,1))
                        last = (self.proc.pid, seconds, now)
                        ram = round(int(stats[23])*os.sysconf('SC_PAGE_SIZE')/2**20)
                    self.history.append([cpu,ram,round(self.snapshot.get('tps',0),2), len(self.snapshot.get('players',[]))])
                    if self.plan:
                        self.advance_plan(now)
                    elif self.status() == 'online' and not self.occupied():
                        if self.cfg['sleep'] and now-self.active >= self.cfg['sleep']*60:
                            self.task('sleep')
                        elif now >= next_backup and time.strftime('%H:%M') == '23:40':
                            self.task('backup')
                            next_backup = now+3600
            except (OSError,ValueError) as e:
                print(e)
