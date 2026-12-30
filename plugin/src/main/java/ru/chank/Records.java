package ru.chank;

import com.google.gson.*;
import org.bukkit.*;
import org.bukkit.entity.Player;
import org.bukkit.event.*;
import org.bukkit.event.block.*;
import org.bukkit.event.entity.PlayerDeathEvent;
import org.bukkit.event.player.*;

import java.io.IOException;
import java.nio.file.*;
import java.time.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.logging.*;

final class Records implements Listener {
    private static final Path ROOT = Path.of("world", "chank4");
    private static final ZoneId ZONE = ZoneId.of("Europe/Moscow");
    private static final Statistic[] MOVEMENT = Arrays.stream(Statistic.values())
        .filter(stat -> stat.name().endsWith("_ONE_CM")).toArray(Statistic[]::new);
    private final Map<UUID, Entry> entries = new HashMap<>();
    private final Map<UUID, String> pending = new ConcurrentHashMap<>();
    private final ExecutorService writer = Executors.newSingleThreadExecutor();
    private final Logger log;
    private static final Gson JSON = new Gson();

    Records(Logger log) { this.log = log; }

    private record Death(long at, String cause, int x, int y, int z, String world) {}

    private static final class Entry {
        long placed, broken, cm, since = Instant.now().getEpochSecond();
        int ticks, diamonds, mobs, deaths, kills;
        String skin;
        boolean slim;
        TreeMap<String, Long> days = new TreeMap<>();
        List<Death> recent = new ArrayList<>();
        Map<String, Long> awards = new HashMap<>();
        transient int previous;
    }

    private Entry get(Player p) { return entries.get(p.getUniqueId()); }

    static int diamonds(Player p) {
        return p.getStatistic(Statistic.MINE_BLOCK, Material.DIAMOND_ORE)
            + p.getStatistic(Statistic.MINE_BLOCK, Material.DEEPSLATE_DIAMOND_ORE);
    }

    @EventHandler(priority = EventPriority.MONITOR) public void join(PlayerJoinEvent e) {
        var p = e.getPlayer();
        try {
            var id = p.getUniqueId();
            var path = ROOT.resolve(id + ".json");
            var data = entries.get(id);
            if (data == null) {
                // A fast reconnect can race the previous asynchronous flush.
                var latest = pending.get(id);
                if (latest == null && Files.exists(path)) latest = Files.readString(path);
                data = latest == null ? new Entry() : JSON.fromJson(latest, Entry.class);
                if (data == null) throw new IOException("Empty profile");
                // Include blocks mined before this plugin was installed.
                var stats = Path.of("world", "players", "stats", id + ".json");
                if (Files.exists(stats)) {
                    var mined = JsonParser.parseString(Files.readString(stats)).getAsJsonObject()
                        .getAsJsonObject("stats").getAsJsonObject("minecraft:mined");
                    if (mined != null) data.broken = Math.max(data.broken,
                        mined.asMap().values().stream().mapToLong(JsonElement::getAsLong).sum());
                }
                entries.put(id, data);
            }
            data.previous = p.getStatistic(Statistic.PLAY_ONE_MINUTE);
        } catch (RuntimeException | IOException ex) {
            log.log(Level.WARNING, "Cannot load stats for " + p.getUniqueId(), ex);
        }
    }

    @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
    public void place(BlockPlaceEvent e) {
        var data = get(e.getPlayer());
        if (data != null && e.canBuild())
            data.placed += e instanceof BlockMultiPlaceEvent multi ? multi.getReplacedBlockStates().size() : 1;
    }

    @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
    public void broken(BlockBreakEvent e) {
        var data = get(e.getPlayer());
        if (data != null) data.broken++;
    }

    @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
    public void death(PlayerDeathEvent e) {
        var p = e.getEntity();
        var data = get(p);
        if (data == null) return;
        var pos = p.getLocation();
        var cause = e.getDamageSource().getDamageType().getKey().getKey();
        data.recent.addFirst(new Death(Instant.now().getEpochSecond(), cause,
            pos.getBlockX(), pos.getBlockY(), pos.getBlockZ(), p.getWorld().getName()));
        if (data.recent.size() > 20) data.recent.removeLast();
    }

    @EventHandler public void award(PlayerAdvancementDoneEvent e) {
        var data = get(e.getPlayer());
        if (data != null && e.getAdvancement().getDisplay() != null)
            data.awards.put(e.getAdvancement().getKey().toString(), Instant.now().getEpochSecond());
    }

    @EventHandler(priority = EventPriority.MONITOR)
    public void leave(PlayerQuitEvent e) {
        sample(e.getPlayer());
        entries.remove(e.getPlayer().getUniqueId());
    }

    void flush() { Bukkit.getOnlinePlayers().forEach(this::sample); }

    private void sample(Player p) {
        var data = get(p);
        if (data == null) return;
        data.ticks = p.getStatistic(Statistic.PLAY_ONE_MINUTE);
        long delta = Math.max(0, data.ticks - data.previous);
        data.previous = data.ticks;
        data.days.merge(LocalDate.now(ZONE).toString(), delta, Long::sum);
        while (data.days.size() > 90) data.days.pollFirstEntry();
        data.diamonds = diamonds(p);
        data.mobs = p.getStatistic(Statistic.MOB_KILLS);
        data.kills = p.getStatistic(Statistic.PLAYER_KILLS);
        data.deaths = p.getStatistic(Statistic.DEATHS);
        data.cm = 0;
        for (var stat : MOVEMENT) data.cm += p.getStatistic(stat);
        var textures = p.getPlayerProfile().getTextures();
        data.skin = textures.getSkin() == null ? null : textures.getSkin().getPath();
        data.slim = textures.getSkinModel().name().equals("SLIM");
        var id = p.getUniqueId();
        var target = ROOT.resolve(id + ".json");
        var snapshot = JSON.toJson(data);
        pending.put(id, snapshot);
        writer.execute(() -> {
            try {
                Files.createDirectories(ROOT);
                var tmp = Files.createTempFile(ROOT, ".record-", ".tmp");
                try {
                    Files.writeString(tmp, snapshot);
                    Files.move(tmp, target, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
                    pending.remove(id, snapshot);
                } finally {
                    Files.deleteIfExists(tmp);
                }
            } catch (IOException ex) {
                log.log(Level.WARNING, "Cannot save " + target, ex);
            }
        });
    }

    void close() {
        flush();
        writer.close();
    }
}
