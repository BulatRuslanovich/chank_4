"""Paper lifecycle, policy, console, and cold world backups."""
from collections import deque
import json
import math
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
from configuration import CONFIGS
from discs import Discs
from paintings import Paintings
from delivery import Delivery
from generation import Generation
from caimack import Library
from maintenance import Plan, notice
from rules import WorldRules
from rulebook import RULES
import addons
import motd
import worldzip
from worldzip import WORLDS
from versions import START_TIMEOUT, Versions
from world_slot import WorldRestore, WorldSlot
import world_version
from profiles import color
from skin_links import SkinLinks
from store import APP, GAME, LOCK, NAME, ROOT, Store, write

BACKUPS = ROOT / 'backups'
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
        with zipfile.ZipFile(tmp, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=1) as z:
            for world in WORLDS:
                root = GAME / world
                try:
                    root.lstat()
                except FileNotFoundError:
                    continue
                for p, _ in worldzip.regular_files(root):
                    if p.name != 'session.lock':
                        z.write(p, p.relative_to(GAME))
        if progress:
            progress('Проверка новой копии')
        worldzip.check(tmp)
        with tmp.open('r+b') as stream:
            os.fsync(stream.fileno())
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


def restore(name, keep, *, saved=(), progress=None, target=None):
    source = find_archive(name)
    stage = ROOT / 'restore'
    if stage.exists():
        raise ValueError('Осталась незаконченная операция восстановления')
    change = WorldRestore(GAME)
    change.check_free()
    with zipfile.ZipFile(source) as z:
        if target:
            world_version.archived(z).check(target, exact=True)
        report = worldzip.verify(z, capacity=shutil.disk_usage(ROOT).free // 2)
        backup(keep, source, saved=saved, progress=progress)
        if report['size'] > shutil.disk_usage(ROOT).free:
            raise ValueError('После создания копии не хватает места для распаковки')
        if progress:
            progress('Распаковка и восстановление мира')
        change.replace(z)


class Game:
    def __init__(self):
        recovered = WorldSlot(GAME).recover()
        restored = WorldRestore(GAME).recover()
        GAME.mkdir(exist_ok=True)
        BACKUPS.mkdir(exist_ok=True)
        self.skin_links = SkinLinks()
        self.store = Store(ROOT / 'panel.json')
        self.generation = Generation(ROOT / 'generation.json', self.store)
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
        self.paper = Versions(GAME, json.loads(VERSIONS.read_text()) if VERSIONS.exists() else {})
        self.versions = self.paper.labels()
        if restored:
            self.store.event('Прерванное восстановление отменено. Возвращён исходный мир')
        if recovered:
            self.store.event('Прерванное обновление отменено. Восстановлен предыдущий каталог сервера')
        self.fault = self.paper.selection_error

    def status(self):
        if self.job:
            return self.job
        if self.proc:
            if not self.heartbeat:
                return 'starting' if time.monotonic() - self.started < START_TIMEOUT else 'stale'
            return 'online' if time.monotonic() - self.heartbeat < 12 else 'stale'
        return 'error' if self.fault else self.cfg['mode']

    def prepare(self, upgrading=False):
        if os.getenv('EULA') != 'true':
            raise ValueError('Требуется принятие Minecraft EULA')
        if (ROOT / 'restore').exists() or WorldRestore(GAME).stage.exists():
            raise ValueError('Проверьте незавершённое восстановление')
        jar = self.paper.launch_jar(upgrading)
        plugins = GAME / 'plugins'
        (GAME / 'cache').mkdir(exist_ok=True)
        self.launched = addons.selection(self.cfg)
        addons.install(plugins, self.launched)
        motd.install(plugins, self.cfg.get('motd', motd.DEFAULT))
        addons.copy(APP / 'Chank.jar', plugins / 'Chank.jar')
        if self.cfg['skins']:
            addons.copy(APP / 'SkinsRestorer.jar', plugins / 'SkinsRestorer.jar')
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
        return jar

    def start(self):
        with LOCK:
            if self.proc or self.job or self.closing:
                raise ValueError('Сервер уже запущен или занят')
            self.launch()

    def launch(self, upgrading=False):
        with LOCK:
            if self.proc or self.closing:
                raise ValueError('Сервер уже запущен или занят')
            jar = self.prepare(upgrading)
            self.fault = ''
            self.skin_links = SkinLinks()
            self.token = secrets.token_hex(32)
            self.ready.clear()
            p = self.proc = subprocess.Popen(
                ['java', '-Xms768M', '-Xmx4G', '-XX:ActiveProcessorCount=4',
                 '-Dorg.sqlite.tmpdir=' + str(GAME / 'cache'),
                 '-Duser.home=' + str(ROOT), '-Dterminal.jline=false', '-Dterminal.ansi=false',
                 '-jar', str(jar), 'nogui'], cwd=GAME,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, errors='replace', env=dict(os.environ, CHANK_TOKEN=self.token))
            self.started = self.active = time.monotonic()
            # Keep the previous boot mode durable until a trial actually commits.
            if not upgrading:
                self.cfg['mode'] = 'running'
            threading.Thread(target=self.monitor, args=(p,), daemon=True).start()
            self.store.event('Запуск Paper')

    def monitor(self, p):
        for line in p.stdout:
            line = re.sub(r'\x1b\[[0-9;]*m', '', line.rstrip())
            with LOCK:
                self.log.append(line[:1200])
            print(line)
        code = p.wait()
        with LOCK:
            self.proc = None
            self.ready.set()
            self.heartbeat = 0
            self.skin_links = SkinLinks()
            self.token = secrets.token_hex(32)
            self.snapshot = {}
            try:
                self.generation.stopped()
                self.rules.reload()
            except (OSError, ValueError) as exc:
                print('Paper state:', exc)
            if self.atlas.dirty and not self.atlas.error:
                try:
                    self.atlas.save()
                except OSError as exc:
                    print('Atlas:', exc)
            if self.plan:
                self.cancel_plan(self.plan.id, 'Paper остановлен')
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
        self.skin_links.links.pop(name, None)
        peer = self.peers.get(name)
        if peer:
            try:
                peer.shutdown(2)
            except OSError:
                pass

    def heartbeat_data(self, data):
        with LOCK:
            players = data['players']
            rules = data.get('rules', {})
            tiles = data['tiles']
            if (not isinstance(players, list)
                    or any(not isinstance(p, dict) or not NAME.fullmatch(p.get('name', '')) for p in players)
                    or not isinstance(tiles, dict) or not isinstance(rules, dict)
                    or not isinstance(data.get('enabledPlugins', {}), dict)
                    or not isinstance(data.get('chunky', {}), dict)
                    or any(type(data[k]) is not int for k in ('spawnX', 'spawnZ'))
                    or any(type(data[k]) not in (int, float) or not math.isfinite(data[k])
                           for k in ('mspt', 'tps') if k in data)):
                raise ValueError('Некорректный снимок состояния Paper')
            snapshot = {k: data[k] for k in ('players', 'time', 'weather', 'tps', 'mspt', 'spawnX', 'spawnZ',
                                            'enabledPlugins', 'runtime') if k in data}
            self.rules.update(rules)
            snapshot['dimensions'] = list(rules)
            try:
                self.atlas.update(tiles, dict(x=data['spawnX'], z=data['spawnZ']))
            except OSError as exc:
                print('Atlas:', exc)
            self.snapshot = snapshot
            command = self.generation.exchange(data.get('chunky'), self)
            delivery = self.delivery.exchange(data.get('receipt'))
            self.heartbeat = time.monotonic()
            if players:
                self.active = self.heartbeat
            self.ready.set()
            members = self.cfg['members']
            return {'skinLinks': self.skin_links.exchange(self, data.get('skinRequests')),
                    'delivery': delivery, 'chunky': command, 'pins': [p for p in self.atlas.pins.values() if p['shared']],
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
                target = self.paper.identity
            with stream:
                try:
                    with zipfile.ZipFile(stream) as archive:
                        report = worldzip.verify(archive, capacity=shutil.disk_usage(ROOT).total)
                        try:
                            release = world_version.archived(archive)
                            report.update(minecraft=release.minecraft, build=release.build)
                            if not target:
                                raise ValueError('Не выбрана версия сервера')
                            release.check(target, exact=True)
                        except ValueError as exc:
                            report['blocked'] = str(exc)
                        return report
                except zipfile.BadZipFile as exc:
                    raise ValueError('Повреждённый ZIP-архив') from exc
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
            if self.generation.busy:
                raise ValueError('Сначала поставь генерацию на паузу')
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
            if self.generation.busy and action != 'off':
                raise ValueError('Сначала поставь генерацию на паузу')
            if action == 'restore' and self.generation.unfinished:
                raise ValueError('Сначала отмени задачу Chunky для текущего мира')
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
            try:
                threading.Thread(target=self.operate, args=(action,archive), daemon=True).start()
            except RuntimeError as exc:
                self.job = self.phase = ''
                raise ValueError('Не удалось запустить обслуживание сервера') from exc

    def request_stop(self, p):
        # Paper can reject a queued console command before its world is loaded.
        self.ready.wait(max(0, 75 - (time.monotonic() - self.started)))
        with LOCK:
            if self.proc is p and p.poll() is None:
                self.send('stop')

    def stop_process(self, failed=False):
        p = self.proc
        if not p:
            return
        try:
            if failed:
                with LOCK:
                    if self.proc is p and p.poll() is None:
                        self.send('stop')
            else:
                self.request_stop(p)
            p.wait(30 if failed else 100)
        except (subprocess.TimeoutExpired, BrokenPipeError):
            if not failed:
                raise ValueError('Paper не подтвердил штатную остановку')
            # Only the unverified candidate may be terminated. Its predecessor
            # remains intact on disk until wait_ready has succeeded.
            p.terminate()
            try:
                p.wait(20)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait(10)
        while True:
            with LOCK:
                if self.proc is not p:
                    break
            time.sleep(.05)
        if p.returncode != 0 and not failed:
            raise ValueError('Paper завершился аварийно')

    def shutdown(self):
        # A maintenance job can still be writing a backup or reverting a trial.
        # Wait for the owner, then recheck for a process that still needs a stop.
        with LOCK:
            self.closing = True
        while self.job:
            time.sleep(.2)
        with LOCK:
            p = self.proc
        if p:
            self.request_stop(p)
        while self.proc:
            time.sleep(.2)

    def switch_source(self, name):
        return find_archive(name)

    def switch_backup(self, source):
        # Don't rotate any existing backup until the new, pinned copy is safe.
        name = backup(len(archives()) + 1, source, saved=self.cfg.get('savedBackups', {}), progress=self.progress)
        with LOCK:
            title = f"До обновления · {self.versions['Minecraft']} #{self.versions['Paper']}"
            self.cfg.setdefault('savedBackups', {})[name] = title
            self.store.event('Закреплена копия перед обновлением · ' + name)

    def reload_world(self):
        self.versions = self.paper.labels()
        self.atlas = Atlas(GAME / 'world')
        self.rules.reload()
        self.history.clear()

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
                self.stop_process()
            copies = archives()
            due = not copies or time.time()-copies[0].stat().st_mtime > 86400
            if action == 'restore':
                if not self.paper.identity:
                    raise ValueError('Не выбрана версия сервера')
                restore(archive, self.cfg['keep'], saved=self.cfg.get('savedBackups', {}),
                        progress=self.progress, target=self.paper.identity)
                with LOCK:
                    self.reload_world()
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

    def state(self, view='full'):
        now = time.monotonic()
        disk = shutil.disk_usage(ROOT)
        copies = []
        for path in archives():
            stat = path.stat()
            copies.append([path.name, stat.st_size, int(stat.st_mtime)])
        online = {p['name'] for p in self.snapshot.get('players', [])}
        logs = list(self.log) if view in ('full', 'console', 'home') else []
        audit = self.cfg['audit'][:{'full': 300, 'moderation': 300, 'home': 5}.get(view, 0)]
        fault = self.fault
        if self.status() == 'stale' and not self.heartbeat:
            fault = 'Запуск занимает больше трёх минут. Проверь в консоли загрузку мира и плагина Chank.'
        return dict(self.store.public(), motd=self.cfg.get('motd', motd.DEFAULT),
                    atlas=self.atlas.summary(), disk=dict(free=disk.free, total=disk.total),
                    addons={name: dict(enabled=enabled, version=addons.CATALOG[name]['version'],
                                       launched=self.launched.get(name) if self.proc else None)
                            for name, enabled in addons.selection(self.cfg).items()},
                    status=self.status(), fault=fault, rulesRevision=self.rules.revision,
                    generation=self.generation.view(self, disk.free), paper=self.paper.status(),
                    plan=self.plan.view(now) if self.plan else None, phase=self.phase,
                    connecting=len(self.peers.keys() - online),
                    commandRevision=self.command_revision(),
                    log=logs[-20:] if view == 'home' else logs, audit=audit,
                    history=list(self.history) if view in ('full', 'home') else [], versions=self.versions,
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
                        try:
                            stats = Path(f'/proc/{self.proc.pid}/stat').read_text().split()
                            seconds = (int(stats[13])+int(stats[14])) / os.sysconf('SC_CLK_TCK')
                            if last and last[0] == self.proc.pid:
                                cpu = max(0, round(100*(seconds-last[1])/(now-last[2])/4,1))
                            last = (self.proc.pid, seconds, now)
                            ram = round(int(stats[23])*os.sysconf('SC_PAGE_SIZE')/2**20)
                        except (OSError, ValueError, IndexError, AttributeError):
                            # Missing telemetry must not suspend scheduled work or idle sleep.
                            last = None
                    self.history.append([cpu,ram,round(self.snapshot.get('tps',0),2), len(self.snapshot.get('players',[]))])
                    if self.plan:
                        self.advance_plan(now)
                    elif self.status() == 'online' and not self.occupied() and not self.generation.busy:
                        if self.cfg['sleep'] and now-self.active >= self.cfg['sleep']*60:
                            self.task('sleep')
                        elif now >= next_backup and time.strftime('%H:%M') == '23:40':
                            self.task('backup')
                            next_backup = now+3600
            except (OSError,ValueError) as e:
                print(e)
