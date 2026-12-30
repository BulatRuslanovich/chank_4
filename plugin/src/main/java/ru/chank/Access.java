package ru.chank;

import com.google.gson.JsonObject;
import io.papermc.paper.connection.PlayerConfigurationConnection;
import io.papermc.paper.dialog.Dialog;
import io.papermc.paper.event.connection.configuration.AsyncPlayerConnectionConfigureEvent;
import io.papermc.paper.registry.data.dialog.*;
import io.papermc.paper.registry.data.dialog.action.DialogAction;
import io.papermc.paper.registry.data.dialog.input.DialogInput;
import io.papermc.paper.registry.data.dialog.type.DialogType;
import net.kyori.adventure.key.Key;
import io.papermc.paper.event.player.PlayerCustomClickEvent;
import net.kyori.adventure.text.Component;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.TimeUnit;

/** Authorize a configuration connection before admission to the world. */
final class Access implements Listener, AutoCloseable {
    private static final Key SUBMIT = Key.key("chank:login");
    private final Map<PlayerConfigurationConnection, CompletableFuture<JsonObject>> dialogs =
        new ConcurrentHashMap<>();
    private final PanelClient panel;
    private volatile boolean closed;

    Access(PanelClient panel) { this.panel = panel; }

    @Override public void close() {
        closed = true;
        dialogs.values().forEach(answer -> answer.cancel(false));
        dialogs.clear();
    }

    // Keep responses attached to the exact configuration connection, never just a nickname.
    @EventHandler public void login(AsyncPlayerConnectionConfigureEvent event) {
        var c = event.getConnection();
        boolean ok = false;
        try {
            var name = c.getProfile().getName();
            var query = new JsonObject();
            query.addProperty("name", name);
            var access = panel.post("access", query);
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
            if (closed || !c.isConnected()) return;
            c.getAudience().showDialog(dialog);
            var data = answer.get(60, TimeUnit.SECONDS);
            if (!c.isConnected()) return;
            data.addProperty("name", name);
            ok = panel.post("login", data).get("ok").getAsBoolean();
            c.getAudience().closeDialog();
        } catch (InterruptedException stopped) {
            Thread.currentThread().interrupt();
        } catch (Exception ignored) {
            // A timeout, malformed answer or a missing panel always denies access.
            ok = false;
        } finally {
            dialogs.remove(c);
            if ((!ok || closed) && c.isConnected()) c.disconnect(Component.text("Chank 4 • Проверь ник, код и пароль. После 5 ошибок подожди 2 минуты."));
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
}
