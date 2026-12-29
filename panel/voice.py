"""Relay Simple Voice Chat to localhost, applying the game's LAN policy to UDP."""
import select
import socket
import threading
import time

import lan

VOICE = ('127.0.0.1', 24454)
LIMIT = 64
IDLE = 45


def listener(port):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(('0.0.0.0', port))
    sock.setblocking(False)
    return sock


def relay(listeners, active, done, upstream=VOICE):
    # A distinct connected UDP socket preserves the return path for each client.
    clients = {}
    routes = {}
    seen = {}

    def drop(sock):
        del clients[routes.pop(sock)]
        del seen[sock]
        sock.close()

    try:
        while not done.is_set():
            readable, _, _ = select.select([*listeners, *routes], [], [], 1)
            now = time.monotonic()
            online = active()
            for sock in readable:
                try:
                    data, addr = sock.recvfrom(4096)
                    if not online or not data:
                        continue
                    if sock in listeners:
                        if not listeners[sock](addr[0]):
                            continue
                        key = sock, addr
                        peer = clients.get(key)
                        if peer is None:
                            if len(clients) >= LIMIT:
                                continue
                            peer = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                            peer.setblocking(False)
                            peer.connect(upstream)
                            clients[key] = peer
                            routes[peer] = key
                        seen[peer] = now
                        peer.send(data)
                    else:
                        source, client = routes[sock]
                        source.sendto(data, client)
                except OSError:
                    # UDP may return ICMP errors as Paper shuts down.
                    if sock in routes:
                        drop(sock)
            for sock, last in list(seen.items()):
                if not online or now - last >= IDLE:
                    drop(sock)
    finally:
        for sock in [*routes, *listeners]:
            sock.close()


def start(game, done):
    def active():
        return game.status() == 'online' and 'voicechat' in game.snapshot.get('enabledPlugins', {})

    listeners = {listener(24455): lambda ip: True}  # Published only on host loopback
    if lan.GAME_DOMAIN:
        listeners[listener(954)] = lambda ip: True
    elif lan.LAN:
        listeners[listener(24456)] = lan.allowed
    threading.Thread(target=relay, args=(listeners, active, done), daemon=True).start()
