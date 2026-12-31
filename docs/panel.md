# Admin panel

[Setup](../README.md) · [Server operations](server.md) · [Desktop](../overview.png) · [Mobile](m-home.webp)

Use **Ctrl/Cmd + K** to search by section or plugin. Use the bottom bar on mobile.

| Task | Action |
| --- | --- |
| [Sign in](login.webp) | Change the initial password. A new login ends the previous session. |
| [Appearance](appearance.webp) | Pick a theme, font and cover in the palette menu. Preferences stay in the browser. |
| Access | Invite an exact username. Codes expire in 24 hours. Players set an 8–64 character password on first login. |
| [Console](console.png) | Tab completes commands. Up recalls previous input. |
| [Map](map.webp) | Select a point to add a marker or start generation. Shared markers appear in `/atlas`. |
| [Rules](world.png) · [Mobile](world-mobile.png) | Select a dimension, edit values and [review changes](review.png) before applying. |
| [Chunky](generation.png) | Select dimension, center, shape, radii in blocks and a limit of 1–100 chunks/s. Pause before sleep. Resume explicitly. Cancel keeps generated chunks. |
| [MiniMOTD](motd.png) | Set the title, online and sleeping lines. Preview both states before saving. The client controls the local list name. |
| [Paper](versions.png) | Refresh the catalog, select a stable build, download, verify and [switch](server.md#paper). |
| Files | Stop Paper to edit YAML. The panel saves a `.bak` and rejects stale edits. |
| Media | Upload MP3 up to 50 MiB or import MP3/FLAC from Caimack. Give discs and paintings to connected players. |

Voice and discs require a matching [Simple Voice Chat client](https://modrinth.com/mod/simple-voice-chat). Use `/chank` for player stats and `/atlas stop` to end navigation.

## LolyMC skins

Enable SkinsRestorer in Plugins and use a server with [public HTTPS](server.md#network). After joining, run `/lolyskin` and click the private copy action. In LolyMC use **Профили → Применить на сервере → Вставить ссылку** with the same nickname. Verify the panel hostname before confirming. Remain in game until SkinsRestorer replies. A link expires after three minutes, on replacement or on disconnect.

On a LAN-only installation players can paste LolyMC's generated `/skin url` command directly into Minecraft if SkinsRestorer permits it. The server needs internet access to resolve the texture. See the [SkinsRestorer player guide](https://skinsrestorer.net/docs/features/skin-upload).
