"""Single in-flight, one-shot item delivery via the authenticated Paper heartbeat."""
import secrets
import threading
import time

from store import LOCK


class Delivery:
    def __init__(self):
        self.pending = None

    def give(self, game, kind, key, name):
        with LOCK:
            if game.status() != 'online' or game.closing:
                raise ValueError('Сначала запусти сервер')
            if kind == 'disc' and not all(game.snapshot.get('enabledPlugins', {}).get(p)
                       for p in ('voicechat', 'CustomDiscs', 'packetevents')):
                raise ValueError('Проверь запуск CustomDiscs, PacketEvents и Simple Voice Chat')
            if (not any(p['name'] == name for p in game.snapshot.get('players', []))
                    or not game.store.allowed(name) or game.store.member(name)['pending']):
                raise ValueError('Выбери игрока в сети с доступом к серверу')
            if self.pending:
                raise ValueError('Дождись выдачи предыдущего предмета')
            if kind == 'disc':
                track, path = game.discs.find(key)
                label = track['artist'] + ' — ' + track['title']
                item = 'Пластинка'
            else:
                painting, path = game.paintings.find(key)
                label = painting['title']
                item = 'Картина'
            request = dict(kind=kind, id=secrets.token_hex(16), player=name, file=path.name, label=label,
                           expires=int(time.time()*1000) + 6000)
            done = threading.Event()
            self.pending = dict(request=request, done=done, sent=False, result=None)
        try:
            done.wait(10)
            with LOCK:
                result = self.pending['result']
                if result is None:
                    raise ValueError('Нет подтверждения от Paper. Проверь инвентарь перед повторной выдачей')
                if result != 'ok':
                    raise ValueError(result)
                game.store.event(f'{item} для {name} · {label}')
        finally:
            with LOCK:
                self.pending = None

    def exchange(self, receipt):
        # Never resend an item when a heartbeat response or receipt is lost.
        job = self.pending
        if job:
            if not job['sent']:
                job['sent'] = True
                return job['request']
            if receipt and receipt.get('id') == job['request']['id']:
                job['result'] = receipt['result']
                job['done'].set()
        return None
