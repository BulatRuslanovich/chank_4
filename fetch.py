"""Download server artifacts in the image build only, verify publisher-provided hashes."""
import hashlib
import json
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode

VERSION = '26.3'
UA = 'Chank4/1.0 (https://github.com/BulatRuslanovich/chank_4)'


def fetch(url):
    if not url.startswith('https://'):
        raise ValueError(url)
    with urlopen(Request(url, headers={'User-Agent': UA}), timeout=90) as r:
        return r.read()


def artifact(name, item, algo):
    data = fetch(item['url'])
    if hashlib.new(algo, data).hexdigest() != (item.get('checksums') or item['hashes'])[algo]:
        raise ValueError('Invalid checksum for ' + name)
    Path(name).write_bytes(data)


def build():
    builds = json.loads(fetch(f'https://fill.papermc.io/v3/projects/paper/versions/{VERSION}/builds'))
    paper = max((b for b in builds if b['channel'] == 'STABLE'), key=lambda b: b['id'])
    artifact('paper.jar', paper['downloads']['server:default'], 'sha256')
    params = urlencode({'game_versions': json.dumps([VERSION]), 'loaders': '["paper","spigot","bukkit"]'})
    releases = json.loads(fetch('https://api.modrinth.com/v2/project/skinsrestorer/version?' + params))
    skins = next(v for v in releases if v['version_type'] == 'release')
    artifact('SkinsRestorer.jar', next(f for f in skins['files'] if f['primary']), 'sha512')
    Path('versions.json').write_text(json.dumps({'Paper': str(paper['id']), 'SkinsRestorer': skins['version_number']}))


if __name__ == '__main__':
    build()
