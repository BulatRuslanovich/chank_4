"""Single-owner Chunky job. All transitions are serialized by the Game lock."""
import json
import math
import secrets
import shutil
import time

from store import write

DIMENSIONS = ('overworld', 'the_nether', 'the_end')
ACTIVE = ('starting', 'running', 'pausing', 'resuming', 'cancelling')
FINISHED = ('idle', 'completed', 'cancelled')
RESERVE = 2 * 1024**3


def area(data):
    dimension, shape = data['dimension'], data['shape']
    if dimension not in DIMENSIONS or shape not in ('circle', 'square', 'rectangle'):
        raise ValueError('Выбери измерение и форму области')
    x, z, radius = data['x'], data['z'], data['radius']
    rz = data['radiusZ'] if shape == 'rectangle' else radius
    limit, quiet = data['limit'], data['pauseWithPlayers']
    if (type(quiet) is not bool or any(type(n) is not int for n in (x, z, radius, rz, limit))
            or not 1 <= limit <= 100 or not 16 <= radius <= 10000 or not 16 <= rz <= 10000):
        raise ValueError('Укажи целый радиус 16–10 000 блоков и скорость 1–100 чанков/с')
    if max(abs(x) + radius, abs(z) + rz) > 29999984:
        raise ValueError('Область выходит за границы мира')
    return dict(dimension=dimension, shape=shape, x=x, z=z, radius=radius,
                radiusZ=rz, limit=limit, pauseWithPlayers=quiet)


def required_space(selection):
    # A conservative estimate, not a reservation. Monitor the free space throughout.
    width = 2 * math.ceil(selection['radius'] / 16) + 1
    height = 2 * math.ceil(selection['radiusZ'] / 16) + 1
    return RESERVE + width * height * 65536


class Generation:
    def __init__(self, path, store):
        self.path, self.store = path, store
        self.job = json.loads(path.read_text(encoding='utf8')) if path.exists() else {'state': 'idle'}
        self.pending = None
        self.next_save = self.low_ticks = 0
        self.stopped()

    @property
    def busy(self):
        return self.external or self.job['state'] in ACTIVE

    @property
    def unfinished(self):
        return self.busy or self.job['state'] not in FINISHED

    def stopped(self):
        self.pending = None
        self.available = self.external = self.owns_active = False
        self.absent_since = None
        self.low_ticks = 0
        if self.job['state'] in ACTIVE:
            self.job.update(state='paused', reason='Paper остановлен. Продолжение требует сохранённой задачи Chunky.',
                            rate=0, eta=0)
            self.save()

    def save(self):
        write(self.path, json.dumps(self.job, ensure_ascii=False))
        self.next_save = time.monotonic() + 10

    def view(self, game, free):
        hold = ''
        if self.job['state'] == 'paused' and game.status() == 'online':
            hold = self.blocker(game, self.job['area'], free, resume=True)
        return dict(self.job, available=self.available, external=self.external,
                    ownsActive=self.owns_active, resumeBlocked=hold)

    def blocker(self, game, selection, free, *, resume):
        if self.external:
            return 'В Chunky уже работает другая задача'
        if game.plan:
            return 'Сначала отмени запланированную операцию'
        if selection['pauseWithPlayers'] and game.occupied():
            return 'Дождись выхода игроков' if resume else 'Дождись выхода игроков или измени условие паузы'
        if overloaded(game.snapshot):
            return 'Дождись восстановления сервера до 17 TPS и времени тика не более 50 мс'
        if free < (RESERVE if resume else required_space(selection)):
            return 'Мало свободного места. Освободи диск' if resume else 'Мало свободного места. Уменьши область или освободи диск'
        return ''

    def control(self, game, data):
        op = data['command']
        if game.status() != 'online' or game.closing or not self.available:
            raise ValueError('Запусти мир и дождись готовности Chunky')
        if self.pending or game.plan:
            raise ValueError('Дождись завершения текущего действия или отмени план')
        if self.external and not (self.owns_active and op in ('pause', 'cancel')):
            raise ValueError('В Chunky уже работает другая задача')
        state = self.job['state']
        if op == 'start' and state in FINISHED:
            selection = area(data)
        elif (op == 'pause' and state == 'running' or op == 'resume' and state == 'paused'
              or op == 'cancel' and state in ('running', 'paused')):
            if self.job['task'] != data.get('task'):
                raise ValueError('Задача уже изменилась. Обнови страницу')
            selection = self.job['area']
        else:
            raise ValueError('Это действие сейчас недоступно')
        if op in ('start', 'resume'):
            free = shutil.disk_usage(self.path.parent).free
            if reason := self.blocker(game, selection, free, resume=op == 'resume'):
                raise ValueError(reason)
        if op == 'start':
            self.job = dict(task=secrets.token_hex(12), area=selection, state='idle',
                            percent=0, chunks=0, rate=0, eta=0, started=int(time.time()))
        self.queue(op)

    def queue(self, op, reason=''):
        operation = dict(start='starting', pause='pausing', resume='resuming', cancel='cancelling')[op]
        self.pending = dict(self.job['area'], op=op, id=secrets.token_hex(12))
        self.absent_since = None
        self.previous = self.job['state']
        self.deadline = time.monotonic() + 30
        self.job.update(state=operation, reason=reason)
        self.low_ticks = 0
        self.save()
        labels = dict(start='Запуск', pause='Пауза', resume='Продолжение', cancel='Отмена')
        self.store.event('Chunky · ' + labels[op] + (' · ' + reason if reason else ''))

    def exchange(self, report, game):
        self.available = bool(report is not None and game.snapshot.get('enabledPlugins', {}).get('Chunky'))
        now = time.monotonic()
        if not self.available:
            if self.pending and now >= self.deadline:
                self.job['request'] = self.pending['id']
                self.pending = None
                self.job.update(state='paused', rate=0, eta=0, reason='Нет ответа от API Chunky. Проверь журнал сервера.')
                self.save()
            return None
        old = self.job['state']
        active = report.get('active', False)
        self.external = bool(report.get('external'))
        if self.pending:
            accepted = report.get('id') == self.pending['id']
            if not accepted and now < self.deadline:
                return self.pending
            request_id = self.pending['id']
            self.pending = None
            if not accepted or report.get('error'):
                reason = report.get('error') or 'Нет подтверждения от Chunky'
                self.job.update(state='running' if active else 'paused', reason=reason, rate=0, eta=0)
                if accepted or not active:
                    self.job['request'] = request_id
                if accepted and self.previous == 'idle' and not active:
                    self.job.update(state='cancelled')
                self.owns_active = active and self.job.get('request') == report.get('id')
                self.external = self.external or (active and not self.owns_active)
                self.store.event('Chunky · ' + reason)
                self.save()
                return None
            self.job['request'] = report['id']
        owned = bool(self.job.get('request')) and self.job['request'] == report.get('id')
        self.owns_active = owned and active and old not in FINISHED
        self.external = self.external or (active and (not owned or old in FINISHED))
        # A failed resume may return the adapter's last completed job until
        # another command arrives. Keep the saved progress and the failure.
        if not owned or old in FINISHED or (report.get('error') and not active and old == 'paused'):
            return None
        state = report.get('state')
        if state not in ('running', 'pausing', 'paused', 'cancelling', 'cancelled', 'completed'):
            return None
        if state in ('running', 'pausing', 'cancelling') and not active:
            # The worker may have removed the task just before publishing its last event.
            if self.absent_since is None:
                self.absent_since = now
            if now - self.absent_since < 10:
                return None
            state = 'paused'
            self.job['reason'] = 'Chunky больше не видит задачу. Проверь сохранение или отмени задачу.'
        else:
            self.absent_since = None
        percent = max(0, min(100, round(report.get('percent', 0), 2)))
        chunks = max(0, int(report.get('chunks', 0)))
        if state == 'cancelled':
            # A paused job can be cancelled after the Java adapter restarted.
            percent = max(self.job.get('percent', 0), percent)
            chunks = max(self.job.get('chunks', 0), chunks)
            if report.get('notice') and state != old:
                self.job['reason'] = report['notice']
                self.store.event('Chunky · ' + report['notice'])
        self.job.update(state=state, percent=percent, chunks=chunks,
                        rate=max(0, round(report.get('rate', 0), 1)) if state == 'running' else 0,
                        eta=max(0, int(report.get('eta', 0))) if state == 'running' else 0)
        if state != old:
            self.save()
            if state == 'completed':
                self.store.event('Chunky · Генерация завершена')
            if state not in ACTIVE:
                game.active = now
        elif state in ACTIVE and now >= self.next_save:
            self.save()
        if state == 'running':
            self.low_ticks = self.low_ticks + 1 if overloaded(game.snapshot) else 0
            if shutil.disk_usage(self.path.parent).free < RESERVE:
                self.queue('pause', 'На диске осталось меньше 2 ГиБ')
            elif self.job['area']['pauseWithPlayers'] and game.occupied():
                self.queue('pause', 'К серверу подключился игрок')
            elif self.low_ticks >= 3:
                self.queue('pause', 'TPS ниже 17 или время тика выше 50 мс в трёх последовательных измерениях')
        return self.pending


def overloaded(snapshot):
    return snapshot.get('tps', 0) < 17 or snapshot.get('mspt', 0) > 50
