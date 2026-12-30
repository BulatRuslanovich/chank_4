"""One-shot maintenance for this Paper process. All transitions hold the game lock."""
from dataclasses import dataclass, field
import json
import math
import secrets
import time
from store import NAME

TITLES = {'restart': 'Перезапуск сервера', 'backup': 'Резервная копия мира', 'off': 'Выключение сервера'}
DELAYS = (60, 300, 600)
QUIET = 10
WARNINGS = (300, 60, 30, 10)


def notice(send, message, target='@a'):
    data = [{'text': '◆  Chank 4   ', 'color': '#92efb4', 'bold': True},
            {'text': message, 'color': '#ffda84'}]
    send(f'minecraft:tellraw {target} ' + json.dumps(data, ensure_ascii=False))


@dataclass
class Plan:
    action: str
    delay: int  # zero means wait for an empty server
    id: str = field(default_factory=lambda: secrets.token_hex(8))
    started: float = field(default_factory=time.monotonic)
    empty_since: float | None = None
    last_warning: int | None = None
    informed: set[str] = field(default_factory=set)

    def __post_init__(self):
        if (not isinstance(self.action, str) or self.action not in TITLES
                or type(self.delay) is not int or self.delay not in (0, *DELAYS)):
            raise ValueError('Выбери действие и время из списка')

    @property
    def title(self):
        return TITLES[self.action]

    def remaining(self, now):
        if self.delay:
            end = self.started + self.delay
        elif self.empty_since is not None:
            end = self.empty_since + QUIET
        else:
            return None
        # A monotonic float plus an integer can cross an exponent boundary.
        # Drop sub-microsecond rounding noise before computing whole seconds.
        return max(0, math.ceil(round(end - now, 6)))

    def view(self, now):
        return dict(id=self.id, action=self.action, delay=self.delay, remaining=self.remaining(now))

    def advance(self, now, players, connecting, last_active, send):
        if not self.delay:
            if players or connecting:
                self.empty_since = None
            elif self.empty_since is None or self.empty_since < last_active:
                # A short connection between ticks still resets the quiet window.
                self.empty_since = now
            return self.remaining(now) == 0

        left = self.remaining(now)
        if left == 0:
            return True
        names = {p['name'] for p in players if NAME.fullmatch(p['name'])}
        broadcast = self.last_warning is None or any(left <= w < self.last_warning for w in WARNINGS)
        if names and (broadcast or names - self.informed):
            unit = f'{left // 60} мин' if left % 60 == 0 else f'{left} с'
            message = f'{self.title} через {unit}. Игроки будут отключены.'
            if broadcast:
                notice(send, message)
                self.last_warning = left
            else:
                for name in names - self.informed:
                    notice(send, message, name)
        self.informed = names
        return False
