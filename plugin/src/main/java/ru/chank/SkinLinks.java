package ru.chank;

import com.google.gson.JsonObject;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.event.ClickEvent;
import net.kyori.adventure.text.format.NamedTextColor;
import org.bukkit.Bukkit;
import org.bukkit.command.Command;
import org.bukkit.command.CommandExecutor;
import org.bukkit.command.CommandSender;
import org.bukkit.entity.Player;

import java.util.IdentityHashMap;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.TimeUnit;

/** Only an admitted player can pair the exact live connection with a launcher. */
final class SkinLinks implements CommandExecutor {
    private static final String DOMAIN = System.getenv("PANEL_DOMAIN");
    private static final class Link {
        final String token = UUID.randomUUID().toString().replace("-", "");
        final long created = System.nanoTime();
        boolean announced;
        boolean expired() { return System.nanoTime() - created >= TimeUnit.MINUTES.toNanos(3); }
    }

    private final Map<Player, Link> links = new IdentityHashMap<>();

    @Override public boolean onCommand(CommandSender sender, Command cmd, String label, String[] args) {
        if (!(sender instanceof Player p) || args.length != 0) return false;
        if (DOMAIN == null || DOMAIN.isBlank() || !Bukkit.getPluginManager().isPluginEnabled("SkinsRestorer")) {
            p.sendMessage(Component.text("Привязка LolyMC недоступна. Проверь HTTPS и SkinsRestorer."));
            return true;
        }
        links.put(p, new Link());
        p.sendMessage(Component.text("Получаю одноразовую ссылку для LolyMC…"));
        return true;
    }

    void leave(Player player) { links.remove(player); }

    JsonObject requests() {
        var requests = new JsonObject();
        links.entrySet().removeIf(entry -> entry.getValue().expired() || !entry.getKey().isOnline());
        links.forEach((p, link) -> requests.addProperty(p.getName(), link.token));
        return requests;
    }

    static String command(String skin, String model) {
        if (!skin.matches("[0-9a-f]{32}") || !(model.equals("classic") || model.equals("slim")))
            throw new IllegalArgumentException("Invalid skin");
        return "skin url \"https://minesk.in/" + skin + "\" " + model;
    }

    void apply(JsonObject replies, JsonObject allow) {
        if (replies == null) return;
        var it = links.entrySet().iterator();
        while (it.hasNext()) {
            var entry = it.next();
            var player = entry.getKey();
            var link = entry.getValue();
            if (link.expired() || Bukkit.getPlayer(player.getUniqueId()) != player || !allow.has(player.getName())) {
                it.remove();
                continue;
            }
            if (!replies.has(link.token)) continue;
            var reply = replies.getAsJsonObject(link.token);
            if (!reply.has("skin")) {
                if (!link.announced) {
                    var url = "https://" + DOMAIN + "/api/lolymc/skin#" + player.getName() + "." + link.token;
                    player.sendMessage(Component.text("[Скопировать ссылку]", NamedTextColor.AQUA)
                        .clickEvent(ClickEvent.copyToClipboard(url))
                        .append(Component.text("  LolyMC → Профили → Применить на сервере. Ссылка на 3 минуты, никому не передавай.", NamedTextColor.WHITE)));
                    link.announced = true;
                }
                continue;
            }
            it.remove();
            try {
                // Use the player's permissions and SkinsRestorer cooldown, never the console.
                if (Bukkit.getPluginManager().isPluginEnabled("SkinsRestorer") &&
                        player.performCommand(command(reply.get("skin").getAsString(), reply.get("model").getAsString())))
                    continue;
            } catch (RuntimeException ignored) {
                // Avoid including pairing data in logs or affecting other players.
            }
            player.sendMessage(Component.text("Не удалось передать скин. Используй /skin url вручную."));
        }
    }
}
