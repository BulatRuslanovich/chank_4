package ru.chank;

import com.google.gson.*;
import io.papermc.paper.ServerBuildInfo;
import io.papermc.paper.datacomponent.DataComponentTypes;
import io.papermc.paper.datacomponent.item.TooltipDisplay;
import io.papermc.paper.event.player.AsyncChatEvent;
import io.papermc.paper.plugin.lifecycle.event.types.LifecycleEvents;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.format.NamedTextColor;
import net.kyori.adventure.text.format.TextDecoration;
import org.bukkit.*;
import org.bukkit.entity.Player;
import org.bukkit.event.*;
import org.bukkit.event.player.PlayerCommandPreprocessEvent;
import org.bukkit.event.player.PlayerJoinEvent;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.inventory.ItemStack;
import org.bukkit.permissions.PermissionAttachment;
import org.bukkit.persistence.PersistentDataType;
import org.bukkit.plugin.java.JavaPlugin;

import java.util.*;
import java.util.concurrent.atomic.AtomicBoolean;

public final class Chank extends JavaPlugin implements Listener {
    private final SkinLinks skinLinks = new SkinLinks();
    private final PanelClient panel = new PanelClient();
    private final Access access = new Access(panel);
    private final AtomicBoolean sending = new AtomicBoolean();
    private volatile Set<String> muted = Set.of();
    private final Map<UUID, PermissionAttachment> voiceMutes = new HashMap<>();
    private final WorldRules rules = new WorldRules();
    private final Atlas atlas = new Atlas();
    private final Style style = new Style();
    private final Records records = new Records(getLogger());
    private final Paintings paintings = new Paintings(this);
    private JsonObject deliveryReceipt;
    private PreGeneration generation;

    @Override public void onEnable() {
        Bukkit.getPluginManager().registerEvents(access, this);
        Bukkit.getPluginManager().registerEvents(this, this);
        // A missing optional integration must never disable the authentication gate.
        if (Bukkit.getPluginManager().isPluginEnabled("Chunky")) {
            try {
                generation = new PreGeneration();
            } catch (RuntimeException | LinkageError e) {
                getLogger().warning("Chunky недоступен: " + e);
            }
        }
        Bukkit.getPluginManager().registerEvents(style, this);
        paintings.load();
        Bukkit.getPluginManager().registerEvents(paintings, this);
        Bukkit.getPluginManager().registerEvents(records, this);
        Bukkit.getPluginManager().registerEvents(atlas, this);
        getLifecycleManager().registerEventHandler(LifecycleEvents.COMMANDS, event ->
            CommandCatalog.schedule(this, event.registrar().getDispatcher().getRoot()));
        getCommand("lolyskin").setExecutor(skinLinks);
        getCommand("atlas").setExecutor(atlas);
        Bukkit.getScheduler().runTaskTimer(this, atlas::navigate, 10, 10);
        getCommand("chank").setExecutor(style);
        Bukkit.getScheduler().runTaskTimer(this, style::refresh, 20, 40);
        Bukkit.getScheduler().runTaskTimer(this, records::flush, 100, 200);
        Bukkit.getScheduler().runTaskTimer(this, this::publish, 20, 40);
    }

    @Override public void onDisable() {
        access.close();
        panel.close();
        try {
            if (generation != null) generation.close();
        } finally {
            records.close();
        }
    }

    @EventHandler public void chat(AsyncChatEvent e) {
        if (muted.contains(e.getPlayer().getName())) e.setCancelled(true);
    }

    @EventHandler public void join(PlayerJoinEvent e) {
        syncVoice(e.getPlayer());
    }

    @EventHandler public void leave(PlayerQuitEvent e) {
        skinLinks.leave(e.getPlayer());
        voiceMutes.remove(e.getPlayer().getUniqueId());
    }

    private void syncVoice(Player player) {
        var id = player.getUniqueId();
        if (muted.contains(player.getName())) {
            voiceMutes.computeIfAbsent(id, k -> player.addAttachment(this, "voicechat.speak", false));
        } else {
            var restriction = voiceMutes.remove(id);
            if (restriction != null) restriction.remove();
        }
    }

    @EventHandler public void command(PlayerCommandPreprocessEvent e) {
        if (muted.contains(e.getPlayer().getName()) &&
            e.getMessage().toLowerCase(Locale.ROOT).matches("/(?:[^: ]+:)?(?:me|msg|tell|w|teammsg|tm|say)(?: .*|$)"))
            e.setCancelled(true);
    }

    private JsonArray inventory(ItemStack[] items) {
        var result = new JsonArray();
        for (var item : items) result.add(item == null ? "" : item.getType().name().toLowerCase(Locale.ROOT) + " ×" + item.getAmount());
        return result;
    }

    private JsonObject player(Player p) {
        var info = new JsonObject();
        var pos = p.getLocation();
        info.addProperty("name", p.getName());
        info.addProperty("world", p.getWorld().getName());
        info.addProperty("x", pos.getBlockX());
        info.addProperty("y", pos.getBlockY());
        info.addProperty("z", pos.getBlockZ());
        info.addProperty("health", Math.ceil(p.getHealth()));
        info.addProperty("hunger", p.getFoodLevel());
        info.addProperty("level", p.getLevel());
        info.addProperty("ping", p.getPing());
        info.addProperty("kills", p.getStatistic(Statistic.PLAYER_KILLS));
        info.addProperty("deaths", p.getStatistic(Statistic.DEATHS));
        info.addProperty("minutes", p.getStatistic(Statistic.PLAY_ONE_MINUTE) / 1200);
        info.add("inventory", inventory(p.getInventory().getContents()));
        info.add("ender", inventory(p.getEnderChest().getContents()));
        return info;
    }

    // CustomDiscs 6.0.5 reads the filename from the PDC and the title from lore[0].
    private String giveItem(JsonObject request, JsonObject allow) {
        String name = request.get("player").getAsString();
        Player player = Bukkit.getPlayerExact(name);
        if (player == null || !player.getName().equals(name) || !allow.has(name) || player.isDead())
            return "Игрок вышел, потерял доступ или ещё не возродился";
        if (System.currentTimeMillis() > request.get("expires").getAsLong())
            return "Время выдачи истекло";
        if (request.get("kind").getAsString().equals("painting"))
            return paintings.give(player, request.get("file").getAsString(), request.get("label").getAsString());
        var plugin = Bukkit.getPluginManager().getPlugin("CustomDiscs");
        if (plugin == null || !plugin.isEnabled() || !plugin.getConfig().getBoolean("music-disc-enable", true))
            return "Пластинки отключены в CustomDiscs";
        var item = ItemStack.of(Material.MUSIC_DISC_CAT);
        item.setData(DataComponentTypes.TOOLTIP_DISPLAY, TooltipDisplay.tooltipDisplay()
            .addHiddenComponents(DataComponentTypes.JUKEBOX_PLAYABLE).build());
        var label = Component.text(request.get("label").getAsString(), NamedTextColor.GRAY)
            .decoration(TextDecoration.ITALIC, false);
        item.editMeta(meta -> {
            meta.lore(List.of(label));
            meta.getPersistentDataContainer().set(new NamespacedKey(plugin, "customdisc"),
                PersistentDataType.STRING, request.get("file").getAsString());
        });
        if (!player.getInventory().addItem(item).isEmpty()) return "В инвентаре нет места";
        player.sendMessage(Style.brand().append(Component.text("  Пластинка • ")).append(label));
        return "ok";
    }

    private void publish() {
        if (sending.get()) return;
        var data = new JsonObject();
        var build = ServerBuildInfo.buildInfo();
        var runtime = new JsonObject();
        runtime.addProperty("minecraft", build.minecraftVersionId());
        runtime.addProperty("build", build.buildNumber().orElse(-1));
        runtime.addProperty("java", Runtime.version().feature());
        data.add("runtime", runtime);
        if (generation != null) {
            try {
                data.add("chunky", generation.snapshot());
            } catch (RuntimeException | LinkageError ex) {
                warn("Не удалось прочитать состояние Chunky", ex);
            }
        }
        if (deliveryReceipt != null) data.add("receipt", deliveryReceipt);
        var plugins = new JsonObject();
        for (var plugin : Bukkit.getPluginManager().getPlugins())
            if (plugin.isEnabled()) plugins.addProperty(plugin.getName(), plugin.getPluginMeta().getVersion());
        data.add("enabledPlugins", plugins);
        data.add("rules", rules.snapshot());
        var players = new JsonArray();
        var connected = List.copyOf(Bukkit.getOnlinePlayers());
        connected.forEach(p -> players.add(player(p)));
        var world = Bukkit.getWorlds().getFirst();
        data.add("players", players);
        data.add("skinRequests", skinLinks.requests());
        data.addProperty("tps", Math.min(20, Bukkit.getTPS()[0]));
        data.addProperty("mspt", Bukkit.getAverageTickTime());
        data.addProperty("time", world.getTime());
        data.addProperty("weather", world.isThundering() ? "Гроза" : world.hasStorm() ? "Дождь" : "Ясно");
        data.addProperty("spawnX", world.getSpawnLocation().getBlockX());
        data.addProperty("spawnZ", world.getSpawnLocation().getBlockZ());
        boolean generating = data.has("chunky") && data.getAsJsonObject("chunky").get("active").getAsBoolean();
        data.add("tiles", atlas.sample(world, generating));
        sending.set(true);
        Bukkit.getScheduler().runTaskAsynchronously(this, () -> {
            try {
                var policy = panel.post("heartbeat", data);
                Bukkit.getScheduler().runTask(this, () -> {
                    try {
                        apply(policy, connected);
                    } finally {
                        sending.set(false);
                    }
                });
            } catch (Exception ex) {
                sending.set(false);
                if (ex instanceof InterruptedException) Thread.currentThread().interrupt();
                if (isEnabled()) warn("Нет связи с панелью", ex);
            }
        });
    }

    private long nextWarning;

    private synchronized void warn(String message, Throwable ex) {
        long now = System.nanoTime();
        if (nextWarning == 0 || now - nextWarning >= 0) {
            nextWarning = now + 30_000_000_000L;
            getLogger().warning(message + " (" + ex.getClass().getSimpleName() + ")");
        }
    }

    private void apply(JsonObject policy, List<? extends Player> connected) {
        var names = new HashSet<String>();
        policy.getAsJsonArray("muted").forEach(n -> names.add(n.getAsString()));
        muted = Set.copyOf(names);
        var allow = policy.getAsJsonObject("allow");
        // A player can register or reconnect while the policy is in flight.
        // Match the exact session that the panel saw in this heartbeat.
        for (var p : connected) {
            if (Bukkit.getPlayer(p.getUniqueId()) != p) continue;
            if (allow.has(p.getName())) syncVoice(p);
            else p.kick(Component.text("Доступ отозван"));
        }
        skinLinks.apply(policy.getAsJsonObject("skinLinks"), allow);
        style.colors = policy.getAsJsonObject("colors");
        atlas.sync(policy.getAsJsonArray("pins"));
        if (generation != null && policy.has("chunky") && policy.get("chunky").isJsonObject())
            generation.accept(policy.getAsJsonObject("chunky"));
        deliveryReceipt = null;
        if (policy.has("delivery") && policy.get("delivery").isJsonObject()) {
            var request = policy.getAsJsonObject("delivery");
            var receipt = new JsonObject();
            receipt.add("id", request.get("id"));
            receipt.addProperty("result", giveItem(request, allow));
            deliveryReceipt = receipt;
        }
    }
}
