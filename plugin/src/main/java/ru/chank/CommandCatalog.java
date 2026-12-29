package ru.chank;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.mojang.brigadier.tree.ArgumentCommandNode;
import com.mojang.brigadier.tree.CommandNode;
import com.mojang.brigadier.tree.RootCommandNode;
import org.bukkit.Bukkit;
import org.bukkit.Registry;
import org.bukkit.plugin.java.JavaPlugin;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.util.IdentityHashMap;

/** Read the command graph without parsing, dispatching, or invoking plugin completers. */
final class CommandCatalog {
    private final IdentityHashMap<CommandNode<?>, Integer> indices = new IdentityHashMap<>();
    private final JsonArray nodes = new JsonArray();

    // Wait until all plugins have registered. Only the detached JSON goes to the writer.
    static void schedule(JavaPlugin plugin, CommandNode<?> root) {
        Bukkit.getScheduler().runTask(plugin, () -> {
            var data = new CommandCatalog().snapshot(root);
            Bukkit.getScheduler().runTaskAsynchronously(plugin, () -> {
                try {
                    var folder = Files.createDirectories(plugin.getDataFolder().toPath());
                    var tmp = Files.createTempFile(folder, "commands-", ".tmp");
                    try {
                        Files.writeString(tmp, data.toString());
                        Files.move(tmp, folder.resolve("commands.json"), StandardCopyOption.ATOMIC_MOVE,
                            StandardCopyOption.REPLACE_EXISTING);
                    } finally {
                        Files.deleteIfExists(tmp);
                    }
                } catch (IOException ex) {
                    plugin.getLogger().warning("Не удалось сохранить подсказки консоли: " + ex.getMessage());
                }
            });
        });
    }

    // Paper 26.3 wraps native commands in read-only nodes that reject getChildren().
    // Older or incompatible wrappers still get a name in the top-level list.
    private CommandNode<?> unwrap(CommandNode<?> node) {
        if (!node.getClass().getSimpleName().equals("ShadowBrigNode")) return node;
        try {
            return (CommandNode<?>) node.getClass().getMethod("getHandle").invoke(node);
        } catch (ReflectiveOperationException | ClassCastException ex) {
            return null;
        }
    }

    // Redirects such as "execute run" point back to the root.
    private int visit(CommandNode<?> node) {
        if (!nodes.isEmpty() && node instanceof RootCommandNode<?>) return 0;
        var known = indices.get(node);
        if (known != null) return known;
        int index = nodes.size();
        var entry = new JsonObject();
        nodes.add(entry);
        indices.put(node, index);
        entry.addProperty("name", node.getName());
        if (node instanceof ArgumentCommandNode<?, ?> arg)
            entry.addProperty("argument", arg.getType().getClass().getSimpleName());
        if (node.getRedirect() != null) entry.addProperty("redirect", visit(node.getRedirect()));
        var next = new JsonArray();
        for (var child : node.getChildren()) {
            if (index == 0 && child.getName().contains(":")) continue;
            if (child.getName().startsWith("minecraft:") &&
                node.getChild(child.getName().substring("minecraft:".length())) != null) continue;
            var actual = index == 0 ? unwrap(child) : child;
            if (actual != null) next.add(visit(actual));
            else {
                var literal = new JsonObject();
                literal.addProperty("name", child.getName());
                next.add(nodes.size());
                nodes.add(literal);
            }
        }
        if (!next.isEmpty()) entry.add("next", next);
        return index;
    }

    private JsonArray names(Registry<?> registry) {
        var list = new JsonArray();
        registry.keyStream().map(key -> key.getNamespace().equals("minecraft") ? key.getKey() : key.toString())
            .sorted().forEach(list::add);
        return list;
    }

    private JsonObject snapshot(CommandNode<?> root) {
        visit(root);
        var data = new JsonObject();
        data.add("nodes", nodes);
        data.add("items", names(Registry.ITEM));
        data.add("blocks", names(Registry.BLOCK));
        data.add("entities", names(Registry.ENTITY_TYPE));
        data.add("effects", names(Registry.MOB_EFFECT));
        data.add("enchantments", names(Registry.ENCHANTMENT));
        data.add("biomes", names(Registry.BIOME));
        data.add("sounds", names(Registry.SOUND_EVENT));
        data.add("particles", names(Registry.PARTICLE_TYPE));
        data.add("structures", names(Registry.STRUCTURE));
        data.add("attributes", names(Registry.ATTRIBUTE));
        return data;
    }
}
