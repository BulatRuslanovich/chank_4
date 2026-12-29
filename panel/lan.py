"""Source filtering for LAN-only listeners after Docker DNAT."""
from http.server import ThreadingHTTPServer
from ipaddress import IPv4Address, IPv4Interface
import os

from domains import public_domains
from proxy import Proxy


LAN = IPv4Interface(os.environ['LAN_ADDRESS']) if os.getenv('LAN_ADDRESS') else None
PANEL_DOMAIN, GAME_DOMAIN = public_domains(os.environ)
LOCAL_HOSTS = ('localhost:8414', '127.0.0.1:8414')


def allowed(address):
    return LAN is not None and IPv4Address(address) in LAN.network


class LanOnly:
    def verify_request(self, request, client_address):
        return allowed(client_address[0]) and super().verify_request(request, client_address)


class LanPanel(LanOnly, ThreadingHTTPServer):
    pass


class LanProxy(LanOnly, Proxy):
    pass
