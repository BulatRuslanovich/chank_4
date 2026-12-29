package ru.chank;

import com.google.gson.JsonObject;
import org.bukkit.Bukkit;
import org.bukkit.GameRule;
import org.bukkit.Registry;
import org.bukkit.World;

import java.util.List;
import java.util.Map;
import java.util.WeakHashMap;

/** Only read rules for dimensions Paper has already loaded. */
final class WorldRules {
    private final List<GameRule<?>> rules = Registry.GAME_RULE.stream()
        .filter(rule -> rule.key().namespace().equals("minecraft"))
        .filter(rule -> rule.getType() == Boolean.class || rule.getType() == Integer.class)
        .toList();

    private final Map<World, List<GameRule<?>>> enabled = new WeakHashMap<>();

    private List<GameRule<?>> forWorld(World world) {
        var flags = world.getFeatureFlags();
        return rules.stream().filter(rule -> flags.containsAll(rule.requiredFeatures())).toList();
    }

    JsonObject snapshot() {
        var worlds = new JsonObject();
        for (var world : Bukkit.getWorlds()) {
            var values = new JsonObject();
            if (!world.getKey().namespace().equals("minecraft")) continue;
            for (var rule : enabled.computeIfAbsent(world, this::forWorld)) {
                var value = world.getGameRuleValue(rule);
                if (value instanceof Boolean flag) values.addProperty(rule.key().value(), flag);
                if (value instanceof Integer number) values.addProperty(rule.key().value(), number);
            }
            worlds.add(world.getKey().value(), values);
        }
        return worlds;
    }
}
