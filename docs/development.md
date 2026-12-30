# Development

| Component | Entry points |
| --- | --- |
| Static UI | [Next.js](../frontend/app/) · [Routes](../frontend/lib/routes.ts) · [API](../frontend/lib/api.ts) |
| HTTP and IPC | [Sessions](../panel/main.py) · [Access](../panel/store.py) · [Game proxy](../panel/proxy.py) · [Voice](../panel/voice.py) |
| Lifecycle | [Game](../panel/game.py) · [Maintenance](../panel/maintenance.py) · [Backups](../panel/worldzip.py) |
| Paper | [Catalog](../panel/paper.py) · [Minecraft](../panel/minecraft.py) · [Compatibility](../panel/versions.py) · [NBT](../panel/world_version.py) · [Recovery](../panel/world_slot.py) |
| Chank 1.7 | [Runtime](../plugin/src/main/java/ru/chank/Chank.java) · [Login](../plugin/src/main/java/ru/chank/Access.java) · [IPC](../plugin/src/main/java/ru/chank/PanelClient.java) |
| Chunky | [Job state](../panel/generation.py) · [Java adapter](../plugin/src/main/java/ru/chank/PreGeneration.java) |
| MiniMOTD | [Shared status model](../panel/motd.py) · [Editor](../frontend/components/motd.tsx) |

## Checks

Use Node.js 24, JDK 25, Maven, Python 3.12+, PyYAML, Mutagen and Docker Compose.

```sh
PYTHONPATH=panel python3 -m unittest discover -s tests
python3 -m unittest deploy.test_deploy
mvn -f plugin/pom.xml clean package
npm --prefix frontend ci
npm --prefix frontend test
npm --prefix frontend run build
npm --prefix frontend run check
```

For a new release, verify protocol and data versions against the server JAR, update [plugin pins](../panel/addons.json) and run the [isolated tests](../qa/README.md). Check login, world upgrades and rollback before enabling a release.
