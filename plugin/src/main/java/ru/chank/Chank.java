package ru.chank;

import com.google.gson.*;
import io.papermc.paper.datacomponent.DataComponentTypes;
import io.papermc.paper.datacomponent.item.TooltipDisplay;
import io.papermc.paper.connection.PlayerConfigurationConnection;
import io.papermc.paper.dialog.Dialog;
import io.papermc.paper.event.connection.configuration.AsyncPlayerConnectionConfigureEvent;
import io.papermc.paper.event.player.*;
import io.papermc.paper.plugin.lifecycle.event.types.LifecycleEvents;
import io.papermc.paper.registry.data.dialog.*;
import io.papermc.paper.registry.data.dialog.action.DialogAction;
import io.papermc.paper.registry.data.dialog.input.DialogInput;
import io.papermc.paper.registry.data.dialog.type.DialogType;
import net.kyori.adventure.key.Key;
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

import java.net.URI;
import java.net.http.*;
import java.time.Duration;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;

public final class Chank extends JavaPlugin implements Listener {
    private static final Key SUBMIT = Key.key("chank:login");
    private final Map<PlayerConfigurationConnection, CompletableFuture<JsonObject>> dialogs =
        new ConcurrentHashMap<>();
    private final HttpClient client = HttpClient.newHttpClient();
    private final AtomicBoolean sending = new AtomicBoolean();
    private volatile Set<String> muted = Set.of();
    private final Map<UUID, PermissionAttachment> voiceMutes = new HashMap<>();
    private final WorldRules rules = new WorldRules();
    private final Atlas atlas = new Atlas();
    private final Style style = new Style();
    private final Records records = new Records(getLogger());
    private final Paintings paintings = new Paintings(this);
    private JsonObject deliveryReceipt;

    @Override public void onEnable() {
        Bukkit.getPluginManager().registerEvents(this, this);
        Bukkit.getPluginManager().registerEvents(style, this);
        paintings.load();
        Bukkit.getPluginManager().registerEvents(paintings, this);
        Bukkit.getPluginManager().registerEvents(records, this);
        Bukkit.getPluginManager().registerEvents(atlas, this);
        getLifecycleManager().registerEventHandler(LifecycleEvents.COMMANDS, event ->
            CommandCatalog.schedule(this, event.registrar().getDispatcher().getRoot()));
        getCommand("atlas").setExecutor(atlas);
        Bukkit.getScheduler().runTaskTimer(this, atlas::navigate, 10, 10);
        getCommand("chank").setExecutor(style);
        Bukkit.getScheduler().runTaskTimer(this, style::refresh, 20, 40);
        Bukkit.getScheduler().runTaskTimer(this, records::flush, 100, 200);
        Bukkit.getScheduler().runTaskTimer(this, this::publish, 20, 40);
    }

    @Override public void onDisable() {
        dialogs.values().forEach(f -> f.cancel(false));
        records.close();
        client.close();
    }

    private JsonObject post(String path, JsonObject data) throws Exception {
        var request = HttpRequest.newBuilder(URI.create("http://127.0.0.1:8766/" + path))
            .timeout(Duration.ofSeconds(4))
            .header("Authorization", System.getenv("CHANK_TOKEN"))
            .POST(HttpRequest.BodyPublishers.ofString(data.toString())).build();
        var response = client.send(request, HttpResponse.BodyHandlers.ofString());
        if (response.statusCode() != 200) throw new IllegalStateException("Panel offline");
        return JsonParser.parseString(response.body()).getAsJsonObject();
    }

    // Keep responses attached to the exact configuration connection, never just a nickname.
    @EventHandler public void login(AsyncPlayerConnectionConfigureEvent event) {
        var c = event.getConnection();
        boolean ok = false;
        try {
            var name = c.getProfile().getName();
            var query = new JsonObject();
            query.addProperty("name", name);
            var access = post("access", query);
            if (!access.get("allowed").getAsBoolean()) return;
            boolean registration = access.get("pending").getAsBoolean();
            List<DialogInput> inputs = new ArrayList<>();
            if (registration) inputs.add(DialogInput.text("code", 260, Component.text("Код приглашения"), true, "", 32, null));
            inputs.add(DialogInput.text("password", 260, Component.text(registration ?
                "Придумай пароль для игры (8–64 знака)" : "Пароль для игры"), true, "", 64, null));
            var dialog = Dialog.create(b -> b.empty()
                .base(DialogBase.builder(Style.brand().append(Style.note("  /  " + name)))
                    .canCloseWithEscape(false).inputs(inputs)
                    .afterAction(DialogBase.DialogAfterAction.WAIT_FOR_RESPONSE).build())
                .type(DialogType.notice(ActionButton.create(Component.text("Войти"), null,
                    160, DialogAction.customClick(SUBMIT, null)))));
            var answer = new CompletableFuture<JsonObject>();
            dialogs.put(c, answer);
            c.getAudience().showDialog(dialog);
            var data = answer.get(60, TimeUnit.SECONDS);
            if (!c.isConnected()) return;
            data.addProperty("name", name);
            ok = post("login", data).get("ok").getAsBoolean();
            c.getAudience().closeDialog();
        } catch (Exception ignored) {
            ok = false;
        } finally {
            dialogs.remove(c);
            if (!ok) c.disconnect(Component.text("Chank 4 • Проверь ник, код и пароль. После 5 ошибок подожди 2 минуты."));
        }
    }

    @EventHandler public void click(PlayerCustomClickEvent e) {
        if (!SUBMIT.equals(e.getIdentifier())) return;
        var future = dialogs.get(e.getCommonConnection());
        var response = e.getDialogResponseView();
        if (future == null || response == null) return;
        var data = new JsonObject();
        data.addProperty("password", Objects.toString(response.getText("password"), ""));
        data.addProperty("code", Objects.toString(response.getText("code"), ""));
        future.complete(data);
    }

    @EventHandler public void chat(AsyncChatEvent e) {
        if (muted.contains(e.getPlayer().getName())) e.setCancelled(true);
    }

    @EventHandler public void join(PlayerJoinEvent e) {
        syncVoice(e.getPlayer());
    }

    @EventHandler public void leave(PlayerQuitEvent e) {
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
        if (deliveryReceipt != null) data.add("receipt", deliveryReceipt);
        var plugins = new JsonObject();
        for (var plugin : Bukkit.getPluginManager().getPlugins())
            if (plugin.isEnabled()) plugins.addProperty(plugin.getName(), plugin.getPluginMeta().getVersion());
        data.add("enabledPlugins", plugins);
        data.add("rules", rules.snapshot());
        var players = new JsonArray();
        Bukkit.getOnlinePlayers().forEach(p -> players.add(player(p)));
        var world = Bukkit.getWorlds().getFirst();
        data.add("players", players);
        data.addProperty("tps", Math.min(20, Bukkit.getTPS()[0]));
        data.addProperty("time", world.getTime());
        data.addProperty("weather", world.isThundering() ? "Гроза" : world.hasStorm() ? "Дождь" : "Ясно");
        data.addProperty("spawnX", world.getSpawnLocation().getBlockX());
        data.addProperty("spawnZ", world.getSpawnLocation().getBlockZ());
        data.add("tiles", atlas.sample(world));
        sending.set(true);
        Bukkit.getScheduler().runTaskAsynchronously(this, () -> {
            try {
                var policy = post("heartbeat", data);
                var names = new HashSet<String>();
                policy.getAsJsonArray("muted").forEach(n -> names.add(n.getAsString()));
                muted = names;
                Bukkit.getScheduler().runTask(this, () -> {
                    if (policy.has("delivery") && !policy.get("delivery").isJsonNull()) {
                        var request = policy.getAsJsonObject("delivery");
                        var receipt = new JsonObject();
                        receipt.add("id", request.get("id"));
                        receipt.addProperty("result", giveItem(request, policy.getAsJsonObject("allow")));
                        deliveryReceipt = receipt;
                    } else {
                        deliveryReceipt = null;
                    }
                    atlas.sync(policy.getAsJsonArray("pins"));
                    style.colors = policy.getAsJsonObject("colors");
                    for (var p : Bukkit.getOnlinePlayers()) {
                        syncVoice(p);
                        if (!policy.getAsJsonObject("allow").has(p.getName()))
                            p.kick(Component.text("Доступ отозван"));
                    }
                });
            } catch (Exception ex) {
                getLogger().warning("Нет связи с панелью");
            } finally { sending.set(false); }
        });
    }
}
