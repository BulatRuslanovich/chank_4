package ru.chank;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.event.ClickEvent;
import net.kyori.adventure.text.format.TextColor;
import org.bukkit.Bukkit;
import org.bukkit.Chunk;
import org.bukkit.World;
import org.bukkit.command.Command;
import org.bukkit.command.CommandExecutor;
import org.bukkit.command.CommandSender;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerQuitEvent;

import java.util.*;

final class Atlas implements Listener, CommandExecutor {
    private static final TextColor MINT = TextColor.color(0x92efb4), GOLD = TextColor.color(0xffda84);
    private static final String[] ARROWS = {"↑", "↗", "→", "↘", "↓", "↙", "←", "↖"};
    private record Pin(String name, int x, int z) {}
    private final Map<String, Pin> places = new LinkedHashMap<>();
    private final Map<UUID, String> routes = new HashMap<>();
    private int cursor;

    // First 16 chars are materials for legacy readers, then 16 elevations offset by 320.
    JsonObject sample(World world, boolean generating) {
        var tiles = new JsonObject();
        long start = System.nanoTime();
        var chunks = world.getLoadedChunks();
        int limit = Math.min(chunks.length, generating ? 8 : 32);
        for (int i = 0; i < limit; i++) {
            if (i > 0 && System.nanoTime() - start > 2_000_000L) break;
            Chunk c = chunks[Math.floorMod(cursor++, chunks.length)];
            if (!c.isLoaded()) continue;
            var pixels = new StringBuilder(32);
            var heights = new StringBuilder(16);
            for (int z = 2; z < 16; z += 4) for (int x = 2; x < 16; x += 4) {
                var block = world.getHighestBlockAt(c.getX()*16+x, c.getZ()*16+z);
                String m = block.getType().name();
                pixels.append(m.contains("WATER") ? 'w' : m.contains("LEAVES") ? 'f' :
                    m.contains("SAND") ? 's' : m.contains("SNOW") || m.contains("ICE") ? 'i' :
                    m.contains("STONE") || m.contains("GRAVEL") ? 'r' : m.contains("LAVA") ? 'l' : 'g');
                heights.append((char) (320 + Math.clamp(block.getY(), -64, 319)));
            }
            tiles.addProperty(c.getX()+","+c.getZ(), pixels.append(heights).toString());
        }
        return tiles;
    }

    // Only the main server thread accesses routes and places. No destination loads a chunk.
    void sync(JsonArray shared) {
        var spawn = Bukkit.getWorlds().getFirst().getSpawnLocation();
        places.clear();
        places.put("spawn", new Pin("Спавн", spawn.getBlockX(), spawn.getBlockZ()));
        for (var entry : shared) {
            var p = entry.getAsJsonObject();
            places.put(p.get("id").getAsString(), new Pin(p.get("name").getAsString(),
                p.get("x").getAsInt(), p.get("z").getAsInt()));
        }
    }

    @Override public boolean onCommand(CommandSender sender, Command cmd, String label, String[] args) {
        if (!(sender instanceof Player p)) return true;
        if (args.length == 1 && args[0].equalsIgnoreCase("stop")) {
            routes.remove(p.getUniqueId());
            p.sendActionBar(Style.note("Навигация отключена"));
            return true;
        }
        if (args.length == 1 && places.containsKey(args[0])) {
            routes.put(p.getUniqueId(), args[0]);
            p.sendMessage(Style.note("Отключить указатель  ").append(Component.text("/atlas stop", MINT)
                .clickEvent(ClickEvent.runCommand("/atlas stop"))));
            return true;
        }
        p.sendMessage(Style.brand().append(Style.note("   /   Выбери цель в Верхнем мире")));
        places.forEach((id, pin) -> p.sendMessage(Component.text("  ◆  " + pin.name, MINT)
            .append(Style.note("    X " + pin.x + "   Z " + pin.z))
            .clickEvent(ClickEvent.runCommand("/atlas " + id))));
        return true;
    }

    @EventHandler public void quit(PlayerQuitEvent e) {
        routes.remove(e.getPlayer().getUniqueId());
    }

    void navigate() {
        routes.entrySet().removeIf(entry -> {
            var p = Bukkit.getPlayer(entry.getKey());
            if (p == null) return true;
            var target = places.get(entry.getValue());
            if (target == null) {
                p.sendActionBar(Style.note("Метка больше недоступна"));
                return true;
            }
            if (!p.getWorld().equals(Bukkit.getWorlds().getFirst())) {
                p.sendActionBar(Style.note("Цель в Верхнем мире   •   /atlas stop"));
                return false;
            }
            var pos = p.getLocation();
            double dx = target.x + 0.5 - pos.getX(), dz = target.z + 0.5 - pos.getZ();
            double distance = Math.hypot(dx, dz);
            if (distance <= 4) {
                p.sendActionBar(Component.text("✓  " + target.name + "   •   Ты на месте", MINT));
                return true;
            }
            double angle = Math.toDegrees(Math.atan2(-dx, dz)) - pos.getYaw();
            String arrow = ARROWS[Math.floorMod(Math.round(angle / 45), 8)];
            p.sendActionBar(Component.text(arrow + "   " + target.name, MINT)
                .append(Component.text("    " + Math.round(distance) + " м", GOLD)));
            return false;
        });
    }
}
