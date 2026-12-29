package ru.chank;

import com.google.gson.JsonObject;
import io.papermc.paper.dialog.Dialog;
import io.papermc.paper.registry.data.dialog.DialogBase;
import io.papermc.paper.registry.data.dialog.body.DialogBody;
import io.papermc.paper.registry.data.dialog.type.DialogType;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.format.TextColor;
import net.kyori.adventure.text.format.TextDecoration;
import net.kyori.adventure.title.Title;
import org.bukkit.Bukkit;
import org.bukkit.Statistic;
import org.bukkit.command.*;
import org.bukkit.entity.Player;
import org.bukkit.event.*;
import org.bukkit.event.entity.PlayerDeathEvent;
import org.bukkit.event.player.*;

import java.time.Duration;
import java.util.*;

final class Style implements Listener, CommandExecutor {
    private static final TextColor MINT = TextColor.color(0x92efb4), GREY = TextColor.color(0xa6b6c8),
        GOLD = TextColor.color(0xffda84), RED = TextColor.color(0xff948c);
    JsonObject colors = new JsonObject();

    static Component brand() {
        return Component.text("◆  Chank 4", MINT, TextDecoration.BOLD);
    }

    static Component note(String text) {
        return Component.text(text, GREY);
    }

    private Component name(Player p) {
        var value = colors.get(p.getName());
        return Component.text(p.getName(), value == null ? MINT : TextColor.fromHexString(value.getAsString()));
    }

    private String population() {
        return Bukkit.getOnlinePlayers().size() + " / " + Bukkit.getMaxPlayers();
    }

    private String time(Player p) {
        int minutes = p.getStatistic(Statistic.PLAY_ONE_MINUTE) / 1200;
        return minutes / 60 + " ч " + minutes % 60 + " мин";
    }

    private Component ping(Player p) {
        int ms = Math.max(0, p.getPing());
        return Component.text(ms + " мс", ms < 90 ? MINT : ms < 180 ? GOLD : RED);
    }

    private String dimension(Player p) {
        return switch (p.getWorld().getEnvironment()) {
            case NORMAL -> "Верхний мир";
            case NETHER -> "Незер";
            case THE_END -> "Энд";
            default -> p.getWorld().getName();
        };
    }

    void refresh() {
        var header = Component.newline().append(brand())
            .append(note("   •   Выживание\n        В игре  " + population() + "        \n"));
        var tps = String.format(Locale.ROOT, "%.1f", Math.min(20, Bukkit.getTPS()[0]));
        for (var p : Bukkit.getOnlinePlayers()) {
            var nick = name(p);
            if (!nick.equals(p.displayName())) p.displayName(nick);
            var row = nick.append(note("   ")).append(ping(p));
            if (!row.equals(p.playerListName())) p.playerListName(row);
            p.sendPlayerListHeaderAndFooter(header,
                note("\n   " + dimension(p) + "   •   " + tps + " TPS   \n")
                .append(Component.text("/chank", MINT)).append(note("   Меню сервера\n")));
        }
    }

    @EventHandler public void join(PlayerJoinEvent e) {
        var p = e.getPlayer();
        p.displayName(name(p));
        e.joinMessage(Component.text("+  ", MINT).append(name(p)).append(note(" в игре")));
        p.showTitle(Title.title(brand(), note("Привет, ").append(name(p)).append(note("!  •  /chank")),
            Title.Times.times(Duration.ofMillis(300), Duration.ofSeconds(3), Duration.ofMillis(550))));
    }

    @EventHandler public void leave(PlayerQuitEvent e) {
        e.quitMessage(Component.text("−  ", RED).append(name(e.getPlayer())).append(note(" вышел из игры")));
    }

    @EventHandler public void earned(PlayerAdvancementDoneEvent e) {
        if (e.message() == null || e.getAdvancement().getDisplay() == null) return;
        e.message(Component.text("★  ", GOLD).append(name(e.getPlayer())).append(note("  •  Достижение  "))
            .append(e.getAdvancement().displayName()));
    }

    @EventHandler public void death(PlayerDeathEvent e) {
        if (e.deathMessage() == null) return;
        // Keep the translated cause, killer and weapon from the server.
        e.deathMessage(Component.text("✕  ", RED).append(e.deathMessage())
            .append(note("  •  " + dimension(e.getEntity()))));
    }

    @Override public boolean onCommand(CommandSender sender, Command cmd, String label, String[] args) {
        if (!(sender instanceof Player p)) return true;
        var body = new ArrayList<>(List.of(
            DialogBody.plainMessage(note("Java " + Bukkit.getMinecraftVersion() + "   •   Выживание   •   " + population())),
            DialogBody.plainMessage(name(p).append(note("   /   " + dimension(p) + "   /   ")).append(ping(p))),
            DialogBody.plainMessage(note("Время в игре   ").append(Component.text(time(p), MINT))),
            DialogBody.plainMessage(note("Убито мобов   " + p.getStatistic(Statistic.MOB_KILLS)
                + "     •     Смертей   " + p.getStatistic(Statistic.DEATHS))),
            DialogBody.plainMessage(note("Добыто алмазной руды   " + Records.diamonds(p))),
            DialogBody.plainMessage(Component.text("/atlas   •   Навигация по меткам мира", MINT))
        ));
        var plugins = Bukkit.getPluginManager();
        if (plugins.isPluginEnabled("voicechat"))
            body.add(DialogBody.plainMessage(note("Голос рядом   •   V с модом Simple Voice Chat")));
        if (plugins.isPluginEnabled("CustomDiscs"))
            body.add(DialogBody.plainMessage(note("Свои пластинки   •   Вставь в проигрыватель, слушай с Simple Voice Chat")));
        body.add(DialogBody.plainMessage(note("Картины   •   ПКМ по верхней левой рамке на стене")));
        if (plugins.isPluginEnabled("GSit"))
            body.add(DialogBody.plainMessage(note("/sit   •   Сесть     /lay   •   Лечь     /crawl   •   Ползти")));
        p.showDialog(Dialog.create(b -> b.empty().base(DialogBase.builder(brand()).body(body).build())
            .type(DialogType.notice())));
        return true;
    }
}
