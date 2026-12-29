"""Build the Vanilla+ bundle, preserving packaged defaults except for server policy."""
import hashlib
from pathlib import Path
import shutil
from zipfile import ZipFile

from fetch import fetch
from panel.addons import BUNDLE, CATALOG


def build():
    shutil.copytree(Path('presets'), BUNDLE)
    for name, info in CATALOG.items():
        url = info['url']
        if not url.startswith('https://cdn.modrinth.com/data/'):
            raise ValueError(url)
        data = fetch(url)
        if hashlib.sha512(data).hexdigest() != info['sha512']:
            raise ValueError('Invalid checksum for ' + name)
        jar = BUNDLE / (name + '.jar')
        jar.write_bytes(data)
        with ZipFile(jar) as z:
            if not {'plugin.yml', 'paper-plugin.yml'}.intersection(z.namelist()):
                raise ValueError('Missing Paper plugin descriptor for ' + name)
            if name in ('GSit', 'CustomDiscs'):
                config = z.read('config.yml').decode().replace('\r\n', '\n')
                defaults = {
                    'default-lang: en': 'default-lang: ru',
                    'update-checker:\n  enabled: true': 'update-checker:\n  enabled: false',
                } if name == 'CustomDiscs' else {
                    'lang: en_us': 'lang: ru_ru',
                    'check-for-update: true': 'check-for-update: false',
                    'allow-sit: true': 'allow-sit: false',
                    'lay-rest: true': 'lay-rest: false',
                    'lay-night-skip: true': 'lay-night-skip: false',
                }
                for old, new in defaults.items():
                    if config.count(old) != 1:
                        raise ValueError(f'Check {name} setting {old}')
                    config = config.replace(old, new)
                (BUNDLE / name).mkdir()
                (BUNDLE / name / 'config.yml').write_text(config)


if __name__ == '__main__':
    build()
