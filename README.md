# Chank 4

Private Minecraft Java server with a Russian-language admin panel. Up to 10 players.

| Component | Support |
| --- | --- |
| Server | Paper 26.2 and 26.3, Java 25 |
| Admin panel | Local HTTP or HTTPS through Caddy |
| World | Idle sleep, scheduled maintenance, ZIP backups, Chunky |
| Server list | MiniMOTD with separate online and sleeping messages |

## New installation

Use Docker Compose on Linux. The build and first launch need internet access. Match `CHANK_UID` and `CHANK_GID` to the owner of `state/` (default 1000).

```sh
mkdir -m 700 state
cp -n .env.example .env
```

Set `EULA=true` in `.env` only after accepting the [Minecraft EULA](https://aka.ms/MinecraftEULA).

```sh
docker compose up -d --build --wait
cat state/first-login.txt
```

Open [the panel](http://127.0.0.1:8414/), [sign in](login.png) and change the admin password. Invite players by exact username.

Existing installation — back up [all state](docs/server.md#backups) before replacing the image. Keep the existing `.env`.

**Offline mode.** Game credentials are sent in plaintext. Use a unique game password. Use HTTPS or an SSH tunnel for remote administration.

[Panel](docs/panel.md) · [Operations](docs/server.md) · [Development](docs/development.md) · [Test environment](qa/README.md) · [Verification](docs/revision.md)

[![Chank 4 dashboard](overview.png)](docs/panel.md)
