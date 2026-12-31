"""One-use links issued by the in-game player. All methods run under store.LOCK."""
import re
import secrets
import time
from dataclasses import dataclass

from store import NAME

HEX = re.compile('[0-9a-f]{32}')


@dataclass
class Link:
    token: str
    expires: float
    skin: dict | None = None


class SkinLinks:
    def __init__(self):
        self.links = {}

    @staticmethod
    def allowed(game, name):
        return (game.cfg['skins'] and not game.closing and
                'SkinsRestorer' in game.snapshot.get('enabledPlugins', {}) and
                game.store.allowed(name) and not game.store.member(name)['pending'] and
                any(player['name'] == name for player in game.snapshot.get('players', [])))

    def exchange(self, game, requests):
        """Keep only current connections. Repeat delivery until Paper drops the token."""
        current = {}
        reply = {}
        if isinstance(requests, dict):
            for name, token in requests.items():
                if not (isinstance(name, str) and NAME.fullmatch(name) and
                        isinstance(token, str) and HEX.fullmatch(token) and self.allowed(game, name)):
                    continue
                link = self.links.get(name)
                if link is None or link.token != token:
                    link = Link(token, time.monotonic() + 180)
                current[name] = link
                if time.monotonic() < link.expires:
                    reply[token] = link.skin or {}
        self.links = current
        return reply

    def submit(self, game, authorization, body):
        if set(body) != {'player', 'skin', 'model'}:
            return False
        player, skin, model = body['player'], body['skin'], body['model']
        if not (isinstance(player, str) and NAME.fullmatch(player)
                and isinstance(skin, str) and HEX.fullmatch(skin)
                and model in ('classic', 'slim') and authorization.isascii()):
            return False
        link = self.links.get(player)
        if (link is None or not secrets.compare_digest('Bearer ' + link.token, authorization)
                or time.monotonic() >= link.expires or link.skin is not None
                or game.status() != 'online' or not self.allowed(game, player)):
            return False
        link.skin = {'skin': skin, 'model': model}
        return True
