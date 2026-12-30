"""Provide a verified first-boot version. Managed installations retain their own selection."""
import hashlib
import json
from dataclasses import asdict
from pathlib import Path

from panel.paper import DEFAULT, SKINS, request, stable


def fetch(url):
    if not url.startswith('https://cdn.modrinth.com/data/'):
        raise ValueError(url)
    with request(url) as stream:
        data = stream.read(128 * 1024**2 + 1)
    if len(data) > 128 * 1024**2:
        raise ValueError('Plugin too large')
    return data


def build():
    builds = stable(DEFAULT)
    if not builds:
        raise ValueError('No stable Paper release for ' + DEFAULT)
    paper = builds[0]
    paper.install(Path('paper.jar'))
    skins = fetch(SKINS['url'])
    if hashlib.sha512(skins).hexdigest() != SKINS['sha512']:
        raise ValueError('Invalid checksum for SkinsRestorer')
    Path('SkinsRestorer.jar').write_bytes(skins)
    Path('versions.json').write_text(json.dumps({
        'Paper': str(paper.build), 'Minecraft': DEFAULT, 'SkinsRestorer': SKINS['version'],
        'seed': asdict(paper),
    }))


if __name__ == '__main__':
    build()
