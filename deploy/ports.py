"""Check or restore the two Chank 4 forwards on the home router (UPnP IGD)."""
import argparse
import json
import subprocess
from ipaddress import IPv4Address, IPv4Interface
from pathlib import Path
from urllib.parse import urlsplit
from http.client import HTTPConnection, HTTPException
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape


SERVICE = 'urn:schemas-upnp-org:service:WANIPConnection:1'
FORWARDS = [('TCP', 25565, 'Chank4 Game'), ('UDP', 24454, 'Chank4 Voice')]


def settings():
    raw = subprocess.check_output(['docker', 'compose', 'config', '--format', 'json'],
                                  cwd=Path(__file__).resolve().parents[1])
    config = json.loads(raw)
    env = config['services']['server']['environment']
    if not env.get('GAME_DOMAIN') or not config.get('x-upnp-url'):
        raise ValueError('Выбери публичную конфигурацию и задай UPNP_URL в .env')
    lan = IPv4Interface(env['LAN_ADDRESS'])
    url = urlsplit(config['x-upnp-url'])
    if (url.scheme != 'http' or url.username or not url.hostname or not url.path
            or url.query or url.fragment or not lan.ip.is_private
            or IPv4Address(url.hostname) not in lan.network):
        raise ValueError('Укажи HTTP-адрес UPnP с IPv4 роутера в подсети сервера')
    return str(lan.ip), url


def call(host, router, method, **params):
    args = ''.join(f'<{k}>{escape(str(v))}</{k}>' for k, v in params.items())
    body = (f'<?xml version="1.0"?>'
            f'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
            f's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
            f'<s:Body><u:{method} xmlns:u="{SERVICE}">{args}</u:{method}></s:Body>'
            f'</s:Envelope>')
    connection = HTTPConnection(router.hostname, router.port, timeout=4, source_address=(host, 0))
    try:
        connection.request('POST', router.path, body.encode(), {
            'Content-Type': 'text/xml; charset="utf-8"', 'SOAPAction': f'"{SERVICE}#{method}"',
        })
        response = connection.getresponse()
        root = ET.fromstring(response.read(16384))
    finally:
        connection.close()
    result = {e.tag.split('}')[-1]: e.text for e in root.iter() if not len(e)}
    code = result.get('errorCode')
    if method == 'GetSpecificPortMappingEntry' and code == '714':
        return None  # NoSuchEntryInArray
    if code or response.status != 200 or root.find(f'.//{{*}}{method}Response') is None:
        raise RuntimeError(f'{method} · HTTP {response.status} · UPnP {code}')
    return result


def check(host, router, protocol, port, name, apply):
    key = dict(NewRemoteHost='', NewExternalPort=port, NewProtocol=protocol)
    target = dict(NewInternalClient=host, NewInternalPort=str(port))
    entry = call(host, router, 'GetSpecificPortMappingEntry', **key)
    if entry is None and apply:
        call(host, router, 'AddPortMapping', **key, **target, NewEnabled=1,
             NewPortMappingDescription=name, NewLeaseDuration=0)
        entry = call(host, router, 'GetSpecificPortMappingEntry', **key)
    if entry is None:
        print(f'{protocol} {port} · нет правила')
        return False
    if not target.items() <= entry.items() or entry.get('NewEnabled') not in ('1', 'true'):
        print(f'{protocol} {port} · правило отличается или выключено, оставлено без изменений')
        return False
    print(f'{protocol} {port} → {host}:{port} · OK')
    return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Проверить проброс портов Chank 4 на домашнем роутере')
    parser.add_argument('--apply', action='store_true', help='создать только отсутствующие правила')
    args = parser.parse_args()
    try:
        host, router = settings()
        results = [check(host, router, *forward, args.apply) for forward in FORWARDS]
    except (HTTPException, OSError, ET.ParseError, RuntimeError, ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(f'Проверка UPnP не удалась · {error}') from None
    raise SystemExit(0 if all(results) else 1)
