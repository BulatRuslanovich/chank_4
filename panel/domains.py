"""Public DNS names, shared by the panel and the HTTPS gateway."""
import re

LABEL = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?')


def public_domains(env):
    """No public listeners unless both names have been configured."""
    panel = env.get('PANEL_DOMAIN', '')
    game = env.get('GAME_DOMAIN', '')
    if not panel and not game:
        return None, None
    for key, name in [('PANEL_DOMAIN', panel), ('GAME_DOMAIN', game)]:
        labels = name.split('.')
        if (len(name) > 253 or len(labels) < 2 or labels[-1].isdigit()
                or not all(LABEL.fullmatch(label) for label in labels)):
            raise ValueError(f'{key} must be a lowercase DNS name without a scheme, port or path')
    return panel, game
