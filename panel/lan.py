"""Source filtering for LAN-only listeners after Docker DNAT."""
from http.server import ThreadingHTTPServer
from ipaddress import IPv4Address, IPv4Interface
import os
import threading

from domains import public_domains
from proxy import Proxy


LAN = IPv4Interface(os.environ['LAN_ADDRESS']) if os.getenv('LAN_ADDRESS') else None
PANEL_DOMAIN, GAME_DOMAIN = public_domains(os.environ)
GAME_PORT = int(os.getenv('CHANK_GAME_PORT', '25565'))
if not 1 <= GAME_PORT <= 65535:
    raise ValueError('Проверь CHANK_GAME_PORT')
LOCAL_PORT = int(os.getenv('CHANK_PANEL_PORT', '8414'))
if not 1 <= LOCAL_PORT <= 65535:
    raise ValueError('Проверь CHANK_PANEL_PORT')
LOCAL_HOSTS = (f'localhost:{LOCAL_PORT}', f'127.0.0.1:{LOCAL_PORT}')


def allowed(address):
    return LAN is not None and IPv4Address(address) in LAN.network


class LanOnly:
    def verify_request(self, request, client_address):
        return allowed(client_address[0]) and super().verify_request(request, client_address)


class HttpPanel(ThreadingHTTPServer):
    """Give each listener an independent budget, including the plugin control port."""
    request_queue_size = 32

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.slots = threading.BoundedSemaphore(32)

    def verify_request(self, request, client_address):
        request.settimeout(20)
        return self.slots.acquire(False)

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


class LanPanel(LanOnly, HttpPanel):
    pass


class LanProxy(LanOnly, Proxy):
    pass
