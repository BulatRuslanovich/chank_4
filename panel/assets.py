"""Serve only build outputs. Next embeds its hydration data in inline scripts."""
from base64 import b64encode
from functools import lru_cache
import gzip
from hashlib import sha256
import mimetypes
import re
from urllib.parse import unquote
from pathlib import Path

from store import APP

WEB = APP / 'web'
POLICY = "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'self'"


def policy(html):
    hashes = []
    for script in re.findall(rb'<script>(.*?)</script>', html, re.DOTALL):
        value = b64encode(sha256(script).digest()).decode('ascii')
        hashes.append(f"'sha256-{value}'")
    return POLICY + "; script-src 'self' " + ' '.join(hashes)


def build_index(root):
    paths = {}
    for file in root.rglob('*'):
        if not file.is_file() or file.is_symlink() or not file.resolve().is_relative_to(root.resolve()):
            continue
        key = '/' + file.relative_to(root).as_posix()
        paths[key] = file
        # Next's static router requests flat segment names even when the export
        # stores the page below a dynamic segment. Only alias indexed files.
        if key.endswith('/__PAGE__.txt') and '/__next.' in key:
            paths[key.removesuffix('/__PAGE__.txt') + '.__PAGE__.txt'] = file
        if key.endswith('/index.html'):
            route = key.removesuffix('index.html')
            paths[route] = file
            if route != '/':
                paths[route.rstrip('/')] = file
    return paths


paths = build_index(WEB)
paths['/server-icon.png'] = Path(__file__).with_name('server-icon.png')


@lru_cache(maxsize=64)
def compressed(content):
    """Cache only public build output. Never store session responses or private files."""
    return gzip.compress(content, compresslevel=5, mtime=0)


def lookup(path):
    key = unquote(path.partition('?')[0])
    file = paths.get(key)
    if not file or key.startswith('/api/'):
        return None
    content = file.read_bytes()
    mime = mimetypes.guess_type(file.name)[0] or 'application/octet-stream'
    if file.suffix == '.txt':
        mime = 'text/x-component'
    cache = 'public, max-age=31536000, immutable' if key.startswith('/_next/static/') else 'no-cache'
    return dict(data=content, mime=mime, cache=cache,
                csp=policy(content) if file.suffix == '.html' else POLICY)
