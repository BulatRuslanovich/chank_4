# Operations

[Setup](../README.md) · [Panel](panel.md) · [Compose examples](../.env.example)

## Network

Keep `GAME_BIND=127.0.0.1`. Local ports are 8414/TCP, 25565/TCP and 24454/UDP.

| [Compose overlay](../.env.example) | Requirements |
| --- | --- |
| [LAN](../compose.lan.yaml) | `LAN_IP`, `LAN_PREFIX` |
| [Public](../compose.public.yaml) | LAN settings, `PANEL_DOMAIN`, `GAME_DOMAIN`, [Caddy](../deploy/Caddyfile) on `chank4_web` |
| [Caimack](../compose.caimack.yaml) | `CAIMACK_MUSIC` mounted read-only |

Public ports only — TCP 80/443/25565 and UDP 24454. Keep admin HTTP, internal Paper and IPC private.

Use the [bundled gateway](../compose.caddy.yaml) or connect an existing Caddy to the internal `chank4_web` network. Upstream `chank-panel:8416`.

## Lifecycle

- [Sleep](home.webp) after 15 idle minutes. Allowed logins wake Java. Pings do not. Manual shutdown disables wake.
- [Schedule](maintenance.png) after players leave or in 1, 5 or 10 minutes. Container restarts clear schedules.
- Chunky prevents sleep. Auto-pause below 2 GiB free, after three samples below 17 TPS or above 50 ms/tick, or on login by default.

Host commands — `docker compose exec -T server python3 panel/control.py check`. Other actions — `wake`, `sleep`, `backup`.

## Paper

For an existing world without a version manifest, confirm the detected build or select a newer one if prompted.

1. Clear players, schedules and unfinished generation jobs.
2. Select a stable [PaperMC build](https://docs.papermc.io/misc/downloads-service/). Check Java, plugins and free space.
3. Upgrade the current world, restore a compatible ZIP or start a new world.

**No in-place downgrade.** A ZIP must match the target Minecraft release and use an equal or older Paper build.

The panel verifies both JARs before stopping Java. It pins a backup and tests an isolated copy. Two valid Chank reports confirm the switch. Failed trials restore the previous directory.

## Backups

[Retention](backups.png) defaults to five ZIPs plus pinned copies. Daily backup at 23:40 Moscow time requires an idle, running server.

For full recovery, stop the container and copy `state/` and `.env`. World ZIPs exclude plugin data, media, accounts and JARs.
