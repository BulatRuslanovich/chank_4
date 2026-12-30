"""Version selection, compatibility and a cold, recoverable Paper switch."""
from dataclasses import asdict
from functools import lru_cache
import hashlib
from http.client import IncompleteRead
import json
import os
import threading
import time
from urllib.error import HTTPError, URLError
import zipfile

import addons
import configuration
import minecraft
import paper
import world_version
from store import APP, LOCK, write
from world_slot import WorldRestore, WorldSlot

MANIFEST = '.chank-paper.json'
START_TIMEOUT = 180


def operation_error(exc):
    if isinstance(exc, HTTPError):
        if exc.code == 429:
            return 'PaperMC ограничил частоту запросов. Повтори позже'
        return f'PaperMC отклонил запрос (HTTP {exc.code}). Попробуй позже'
    if isinstance(exc, (URLError, TimeoutError, ConnectionError, IncompleteRead)):
        return 'Нет связи с PaperMC. Проверь подключение сервера к интернету и повтори запрос'
    if isinstance(exc, ValueError):
        return str(exc)
    return 'Не удалось выполнить операцию. Проверь диск и журнал сервера.'


def manifest(path):
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 4096:
            raise ValueError()
        return paper.Build(**json.loads(path.read_text(encoding='utf8')))
    except (OSError, ValueError, TypeError) as exc:
        raise ValueError('Повреждён манифест Paper. Проверь game/' + MANIFEST) from exc


@lru_cache(maxsize=256)
def archive_release(path, modified, size):
    try:
        with zipfile.ZipFile(path) as archive:
            return asdict(world_version.archived(archive))
    except (OSError, ValueError, zipfile.BadZipFile):
        return None


def expected_plugins(cfg):
    enabled = addons.selection(cfg)
    result = {name: addons.CATALOG[name]['version'] for name in enabled if enabled[name]}
    if cfg['skins']:
        result['SkinsRestorer'] = paper.SKINS['version']
    return result | {'Chank': paper.CHANK}


def plugin_issues(cfg, folder, version):
    problems = []
    plugins = folder / 'plugins'
    managed = {'Chank.jar', 'SkinsRestorer.jar', *('Chank4-' + name + '.jar' for name in addons.CATALOG)}
    try:
        pending = configuration.update_folder(folder)
    except (OSError, ValueError) as exc:
        return ['Не удалось проверить каталог обновлений Bukkit · ' + str(exc)]
    for directory in ([plugins, plugins / pending] if pending else [plugins]):
        if directory.is_symlink():
            problems.append('Недопустимая ссылка в каталоге плагинов')
            break
        try:
            if not directory.exists():
                continue
            for path in directory.iterdir():
                if path.suffix.lower() == '.jar' and (path.is_symlink() or directory != plugins or path.name not in managed):
                    problems.append('Неизвестный плагин или отложенное обновление · ' + path.name)
        except OSError:
            problems.append('Не удалось проверить каталог плагинов · ' + directory.name)
    supported = addons.CATALOG | {'SkinsRestorer': paper.SKINS, 'Chank': {'minecraft': paper.RELEASES}}
    for name in expected_plugins(cfg):
        if version not in supported[name]['minecraft']:
            problems.append('Не подтверждена совместимость · ' + name)
    return problems


def verify_bundle(cfg, version):
    """Check the exact code that prepare() will install, not user-provided filenames."""
    for name, release in expected_plugins(cfg).items():
        if name == 'Chank':
            with zipfile.ZipFile(APP / 'Chank.jar') as jar:
                lines = jar.read('plugin.yml').decode().splitlines()
            if (f"version: '{release}'" not in lines or 'main: ru.chank.Chank' not in lines or
                    f"api-version: '{min(paper.RELEASES, key=paper.version_key)}'" not in lines):
                raise ValueError('В образе не найден совместимый Chank')
            continue
        path, meta = ((APP / 'SkinsRestorer.jar', paper.SKINS) if name == 'SkinsRestorer'
                      else (addons.BUNDLE / (name + '.jar'), addons.CATALOG[name]))
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha512').hexdigest()
        if version not in meta['minecraft'] or digest != meta['sha512']:
            raise ValueError('Не прошла проверка плагина ' + name)


def startup_error(snapshot, target, plugins, ready):
    runtime = snapshot.get('runtime', {})
    if runtime != dict(minecraft=target.minecraft, build=target.build, java=paper.RELEASES[target.minecraft]['java']):
        return 'Paper не подтвердил версию игры, сборку или Java'
    loaded = snapshot.get('enabledPlugins', {})
    missing = [k for k, v in plugins.items() if loaded.get(k) != v]
    if missing:
        return 'Не загрузились нужные версии плагинов · ' + ', '.join(missing)
    if extra := sorted(set(loaded) - set(plugins)):
        return 'Запущен непроверенный плагин · ' + ', '.join(extra)
    if not ready:
        return 'Не подключился API Chunky'
    if set(snapshot.get('dimensions', [])) != {'overworld', 'the_nether', 'the_end'}:
        return 'Не все измерения доступны'
    return ''


class Versions:
    def __init__(self, folder, image):
        self.game = folder
        self.slot = WorldSlot(folder)
        self.directory = folder.parent / 'paper'
        self.seed = paper.Build(**image['seed']) if 'seed' in image else None
        self.selected = None
        self.legacy = None
        self.selection_error = ''
        self.error = self.result = self.operation = ''
        self.progress = self.total = self.updated = self.revision = 0
        self.builds = []
        self.blocked = {}
        self.java = None
        self.verified = set()
        self.select()

    def select(self):
        path = self.game / MANIFEST
        if path.exists() or path.is_symlink():
            try:
                self.selected = manifest(path)
            except ValueError as exc:
                # Leave the panel available for a verified re-selection. Never
                # silently substitute the build bundled with the new image.
                self.selection_error = str(exc)
                try:
                    self.legacy = world_version.current(self.game)
                except ValueError as world_error:
                    self.selection_error += ' · ' + str(world_error)
            return
        self.selected = self.seed
        if self.seed:
            # Earlier images had no manifest. Never silently upgrade a world
            # to whatever build happened to be included in this Docker image.
            try:
                live = world_version.current(self.game)
            except ValueError:
                return  # launch_jar will report a readable error in the panel
            if live and live != world_version.WorldVersion(self.seed.minecraft, self.seed.build):
                self.legacy = live

    @property
    def identity(self):
        return self.legacy or self.selected

    def labels(self):
        return dict(Paper=str(self.identity.build) if self.identity else '',
                    Minecraft=self.identity.minecraft if self.identity else paper.DEFAULT,
                    SkinsRestorer=paper.SKINS['version'], Chank=paper.CHANK)

    def path(self, build):
        return self.directory / build.filename

    def launch_jar(self, upgrading=False):
        if self.selection_error:
            raise ValueError(self.selection_error)
        if self.legacy:
            raise ValueError('Мир создан в другой сборке Paper. Выбери стабильную сборку в разделе «Версии сервера»')
        if not self.selected:
            raise ValueError('Не найдена сборка Paper в образе')
        if self.slot.stage.exists() and not upgrading:
            raise ValueError('Не завершено переключение Paper')
        live = world_version.current(self.game)
        if live:
            live.check(self.selected)
            if live.minecraft != self.selected.minecraft and not upgrading:
                raise ValueError('Для обновления мира используй раздел «Версии»')
        path = self.path(self.selected)
        if self.selected == self.seed:
            self.seed.install(path, source=APP / 'paper.jar')
        else:
            self.selected.verify(path)
        self.verified.add(self.selected)
        if not (self.game / MANIFEST).exists():
            write(self.game / MANIFEST, json.dumps(asdict(self.selected)))
        return path.resolve()

    def status(self):
        return dict(action=self.operation, revision=self.revision, error=self.error, result=self.result,
                    bytes=self.progress, total=self.total, updated=self.updated)

    def view(self, game, archives):
        # No internet requests on GET. Inspect only small level.dat entries, outside LOCK.
        sources = []
        for path in archives:
            try:
                info = path.stat()
                version = archive_release(path, info.st_mtime_ns, info.st_size)
                if version:
                    sources.append(dict(name=path.name, **version))
            except OSError:
                continue
        with LOCK:
            options = []
            for build in self.builds:
                options.append(dict(**build.public(), installed=build in self.verified and self.path(build).is_file(),
                                    selected=build == self.identity))
            return dict(self.status(), java=self.java, builds=options, blocked=self.blocked, archives=sources,
                        plugins=expected_plugins(game.cfg), issues={v: self.issues(game, v) for v in paper.RELEASES},
                        current=asdict(self.identity) if self.identity else None,
                        migration=bool(self.legacy))

    def issues(self, game, version):
        problems = plugin_issues(game.cfg, self.game, version)
        required = paper.RELEASES[version]['java']
        if self.java != required:
            problems.append(f'Нужна проверенная Java {required}. Обнаружена {self.java or "неизвестная версия"}')
        if os.getenv('EULA') != 'true':
            problems.append('Для запуска необходимо принять Minecraft EULA')
        return problems

    def find(self, data):
        if type(data.get('build')) is not int:
            raise ValueError('Выбери сборку из каталога')
        for build in self.builds:
            if build.minecraft == data.get('minecraft') and build.build == data['build']:
                return build
        raise ValueError('Стабильная сборка не найдена. Обнови каталог')

    def command(self, game, data):
        # Reserve synchronously with the proxy, maintenance jobs and other HTTP requests.
        with LOCK:
            op = data['command']
            if self.operation or game.closing or game.job:
                raise ValueError('Дождись завершения текущей операции')
            if op not in ('refresh', 'download', 'switch'):
                raise ValueError('Неизвестное действие с Paper')
            target = None
            if op != 'refresh':
                target = self.find(data)
                issues = self.issues(game, target.minecraft)
                if issues:
                    raise ValueError(' • '.join(issues))
            if op == 'switch':
                self.slot.check_free()
                WorldRestore(self.game).check_free()
                if (self.game.parent / 'restore').exists():
                    raise ValueError('Сначала проверь незавершённое восстановление мира')
                if game.status() not in ('sleep', 'off', 'online', 'error') or game.plan or game.rules.busy:
                    raise ValueError('Дождись готовности сервера и отмени запланированные операции')
                if game.occupied() or game.delivery.pending:
                    raise ValueError('Дождись выхода игроков и завершения выдачи предметов')
                if game.generation.unfinished:
                    raise ValueError('Перед переключением заверши или отмени задачу Chunky')
                if target not in self.verified or not self.path(target).is_file():
                    raise ValueError('Сначала скачай и проверь сборку')
                if data.get('source') not in ('current', 'fresh', 'archive'):
                    raise ValueError('Укажи источник мира')
                if data['source'] == 'current':
                    if target == self.identity:
                        raise ValueError('Эта сборка уже выбрана')
                    if self.identity:
                        world_version.WorldVersion(self.identity.minecraft, self.identity.build).check(target)
                if data['source'] == 'archive' and not data.get('archive'):
                    raise ValueError('Выбери совместимую копию')
                if not game.discs.uploading.acquire(False):
                    raise ValueError('Дождись загрузки пластинки')
                game.job = 'switching'
                game.phase = 'Проверка совместимости'
            self.operation = op
            self.total = target.size if op == 'download' else 0
            self.progress = 0
            self.error = self.result = ''
            try:
                threading.Thread(target=self.worker, args=(game, op, data, target), daemon=True).start()
            except RuntimeError as exc:
                self.release(game)
                raise ValueError('Не удалось запустить фоновую операцию с Paper') from exc

    def release(self, game):
        if self.operation == 'switch':
            game.discs.uploading.release()
            game.job = game.phase = ''
        # A cached installation can complete between two browser polls.
        self.revision += 1
        self.operation = ''

    def worker(self, game, op, data, target):
        try:
            if op == 'refresh':
                java = paper.java_version()
                builds, blocked = paper.catalog()
                local = set()
                for build in builds:
                    path = self.path(build)
                    if path.exists():
                        try:
                            build.verify(path)
                            local.add(build)
                        except ValueError:
                            pass
                with LOCK:
                    self.java, self.builds, self.blocked = java, builds, blocked
                    self.verified = local
                    self.updated = int(time.time())
                    self.result = 'Каталог PaperMC обновлён'
            elif op == 'download':
                with LOCK:
                    self.verified.discard(target)
                def update(size):
                    self.progress = size
                    if game.closing:
                        raise ValueError('Загрузка прервана при остановке панели')
                target.install(self.path(target), update, APP / 'paper.jar' if target == self.seed else None)
                with LOCK:
                    self.verified.add(target)
                    self.progress = self.total
                    self.result = f'Paper {target.minecraft} #{target.build} скачан и проверен'
                    game.store.event(self.result)
            else:
                self.switch(game, data, target)
        except Exception as exc:
            with LOCK:
                self.error = operation_error(exc)
                print('Paper:', type(exc).__name__, str(exc))
                game.store.event('Paper · ' + self.error[:200])
        finally:
            with LOCK:
                self.release(game)

    def wait_ready(self, game, target):
        deadline = time.monotonic() + START_TIMEOUT
        first = 0
        error = 'Нет ответа от Chank. Проверь консоль'
        while time.monotonic() < deadline:
            with LOCK:
                if game.closing or not game.proc or game.proc.poll() is not None:
                    raise ValueError('Paper остановлен во время проверки запуска')
                if game.heartbeat:
                    error = startup_error(game.snapshot, target, expected_plugins(game.cfg), game.generation.available)
                    if error:
                        raise ValueError(error)
                    if first and game.heartbeat > first:
                        return
                    first = game.heartbeat
            time.sleep(.25)
        raise ValueError(error or 'Не получено повторное подтверждение от Chank')

    def prepare_runtime(self, game, target):
        game.progress('Проверка серверного файла Minecraft')

        def progress(size, total):
            if game.closing:
                raise ValueError('Загрузка прервана при остановке панели')
            game.progress(f'Загрузка Minecraft {target.minecraft} с сервера Mojang · {size * 100 // total}%')

        return minecraft.prefetch(self.path(target), target.minecraft, self.game, progress)

    def switch(self, game, data, target):
        mode = data['source']
        previous, legacy, error = self.selected, self.legacy, self.selection_error
        old_mode = game.cfg['mode']
        old_fault = game.fault
        was_running = bool(game.proc)
        activated = False
        try:
            self.java = paper.java_version()
            problems = self.issues(game, target.minecraft)
            if problems:
                raise ValueError(' • '.join(problems))
            try:
                target.verify(self.path(target))
            except (OSError, ValueError):
                with LOCK:
                    self.verified.discard(target)
                raise
            verify_bundle(game.cfg, target.minecraft)
            source = game.switch_source(data.get('archive')) if mode == 'archive' else None
            with self.slot.source(source, target) as checked:
                game.progress('Проверка места для архива и изолированной копии')
                self.slot.check_capacity(mode, checked, before_backup=True)
                runtime = self.prepare_runtime(game, target)
                if game.closing:
                    raise ValueError('Переключение прервано при остановке панели')
                if was_running:
                    game.progress('Штатная остановка Paper')
                    game.stop_process()
                if game.closing:
                    raise ValueError('Переключение прервано при остановке панели')
                live = world_version.current(self.game)
                if live:
                    if mode == 'current':
                        live.check(target)
                    game.switch_backup(source)
                game.progress('Подготовка изолированной копии сервера')
                self.slot.prepare(target, mode, checked)
                if runtime:
                    cache = self.slot.candidate / 'cache'
                    cache.mkdir(exist_ok=True)
                    runtime.replace(cache / runtime.name)
            write(self.slot.candidate / MANIFEST, json.dumps(asdict(target)))
            with LOCK:
                if game.closing:
                    raise ValueError('Панель останавливается')
                self.slot.activate()
                activated = True
                self.selected = target
                self.legacy = None
                self.selection_error = ''
                game.reload_world()
                game.progress('Проверка запуска Paper, Chank и плагинов')
                game.launch(upgrading=True)
            self.wait_ready(game, target)
            with LOCK:
                if not game.proc or game.proc.poll() is not None or game.closing:
                    raise ValueError('Paper остановлен до завершения проверки')
                self.slot.commit()
                game.cfg['mode'] = 'running'
                self.result = f'Paper {target.minecraft} #{target.build} запущен. Плагины проверены'
        except Exception:
            # No rollback may touch files while Java is writing them.
            if activated and game.proc:
                game.progress('Остановка непроверенной сборки')
                game.stop_process(failed=True)
            if self.slot.owned:
                self.slot.rollback()
            with LOCK:
                self.selected, self.legacy, self.selection_error = previous, legacy, error
                game.cfg['mode'] = old_mode
                game.fault = old_fault
                if activated:
                    game.reload_world()
                if was_running and not game.proc and not game.closing:
                    game.progress('Возврат к предыдущей сборке')
                    try:
                        game.launch()
                    except (OSError, ValueError) as exc:
                        game.cfg['mode'] = 'off'
                        game.fault = 'Исходный каталог возвращён, но Paper не запустился · ' + str(exc)
                        game.store.event(game.fault)
                        raise ValueError(game.fault) from exc
                game.store.save()
            raise
        else:
            with LOCK:
                game.store.event(self.result)
        finally:
            self.slot.cleanup()
