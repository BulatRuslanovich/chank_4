package ru.chank;

import com.google.gson.Gson;
import net.kyori.adventure.text.Component;
import org.bukkit.*;
import org.bukkit.entity.ItemFrame;
import org.bukkit.entity.Player;
import org.bukkit.event.*;
import org.bukkit.event.player.PlayerInteractAtEntityEvent;
import org.bukkit.inventory.ItemStack;
import org.bukkit.inventory.meta.MapMeta;
import org.bukkit.map.*;
import org.bukkit.persistence.PersistentDataType;

import java.io.IOException;
import java.nio.file.*;
import java.util.*;
import java.util.logging.Level;

final class Paintings implements Listener {
    private static final Gson JSON = new Gson();
    private static final Path WORLD = Path.of("world", "chank4", "paintings");
    private static final int SIDE = 128;
    private final Chank plugin;
    private final NamespacedKey key;
    private final Path library;
    private final Map<String, int[]> mosaics = new HashMap<>();

    Paintings(Chank plugin) {
        this.plugin = plugin;
        key = new NamespacedKey(plugin, "painting");
        library = plugin.getDataFolder().toPath().resolve("paintings");
    }

    // Only the map color indices travel between the panel and Paper.
    @SuppressWarnings("deprecation")
    void load() {
        try {
            Files.createDirectories(library);
            Files.createDirectories(WORLD);
            int[] palette = new int[248];
            for (int i = 4; i < palette.length; i++) palette[i] = MapPalette.getColor((byte)i).getRGB() & 0xffffff;
            save(library.resolve("palette.json"), JSON.toJson(palette).getBytes(java.nio.charset.StandardCharsets.UTF_8));
            try (var files = Files.newDirectoryStream(WORLD, "*.ids")) {
                for (var file : files) {
                    try {
                        String id = file.getFileName().toString().replace(".ids", "");
                        int[] ids = JSON.fromJson(Files.readString(file), int[].class);
                        byte[] image = read(WORLD, id);
                        if (ids.length != image[0] * image[1]) throw new IOException("Invalid map count");
                        for (int i = 0; i < ids.length; i++) attach(Bukkit.getMap(ids[i]), image, i);
                        mosaics.put(id, ids);
                    } catch (IOException | RuntimeException e) {
                        plugin.getLogger().log(Level.WARNING, "Cannot load painting " + file, e);
                    }
                }
            }
        } catch (IOException e) {
            plugin.getLogger().log(Level.WARNING, "Cannot load paintings", e);
        }
    }

    private static void save(Path path, byte[] data) throws IOException {
        var temp = path.resolveSibling(path.getFileName() + ".new");
        Files.write(temp, data);
        Files.move(temp, path, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
    }

    private static byte[] read(Path folder, String id) throws IOException {
        if (!id.matches("[0-9a-f]{64}")) throw new IOException("Invalid painting ID");
        var path = folder.resolve(id + ".pixels");
        if (Files.size(path) > 1048578) throw new IOException("Painting too large");
        byte[] image = Files.readAllBytes(path);
        if (image.length < 2 || image[0] < 1 || image[0] > 8 || image[1] < 1 || image[1] > 8
                || image.length != 2 + image[0] * image[1] * SIDE * SIDE)
            throw new IOException("Invalid painting dimensions");
        return image;
    }

    String give(Player player, String file, String title) {
        String id = file.replace(".pixels", "");
        try {
            byte[] image = read(library, id);
            // Once issued, a painting belongs to the world, including its backups.
            if (!Files.exists(WORLD.resolve(file))) save(WORLD.resolve(file), image);
            var token = ItemStack.of(Material.PAPER);
            token.editMeta(meta -> {
                meta.itemName(Component.text(title + " · " + image[0] + "×" + image[1]));
                meta.lore(List.of(Style.note("Нажми ПКМ по верхней левой рамке")));
                meta.getPersistentDataContainer().set(key, PersistentDataType.STRING, id);
            });
            if (!player.getInventory().addItem(token).isEmpty()) return "В инвентаре нет места";
            player.sendMessage(Style.brand().append(Style.note("  Картина • " + title)));
            return "ok";
        } catch (IOException e) {
            plugin.getLogger().log(Level.WARNING, "Cannot issue painting", e);
            return "Не удалось прочитать или сохранить картину";
        }
    }

    private static void attach(MapView view, byte[] image, int index) {
        int col = index % image[0], row = index / image[0];
        view.setTrackingPosition(false);
        view.setLocked(true);
        view.getRenderers().forEach(view::removeRenderer);
        view.addRenderer(new MapRenderer(false) {
            private boolean drawn;
            @Override @SuppressWarnings("deprecation")
            public void render(MapView map, MapCanvas canvas, Player player) {
                if (drawn) return;
                for (int y = 0; y < SIDE; y++) {
                    int start = 2 + ((row * SIDE + y) * image[0] + col) * SIDE;
                    for (int x = 0; x < SIDE; x++) canvas.setPixel(x, y, image[start + x]);
                }
                drawn = true;
            }
        });
    }

    private int[] maps(String id, byte[] image) throws IOException {
        var ids = mosaics.get(id);
        if (ids != null) return ids;
        ids = new int[image[0] * image[1]];
        for (int i = 0; i < ids.length; i++) {
            var view = Bukkit.createMap(Bukkit.getWorlds().getFirst());
            attach(view, image, i);
            ids[i] = view.getId();
        }
        save(WORLD.resolve(id + ".ids"), JSON.toJson(ids).getBytes(java.nio.charset.StandardCharsets.UTF_8));
        mosaics.put(id, ids);
        return ids;
    }

    private static ItemFrame[] frames(ItemFrame first, int width, int height) {
        var face = first.getFacing();
        if (face.getModY() != 0) return null;
        var origin = first.getLocation();
        var result = new ItemFrame[width * height];
        for (var entity : first.getWorld().getNearbyEntities(origin, width, height, width)) {
            if (!(entity instanceof ItemFrame frame) || frame.getFacing() != face ||
                    frame.isFixed() || !frame.getItem().getType().isAir()) continue;
            var delta = frame.getLocation().subtract(origin);
            int col = delta.getBlockX() * face.getModZ() - delta.getBlockZ() * face.getModX();
            int row = -delta.getBlockY();
            if (delta.getBlockX() * face.getModX() + delta.getBlockZ() * face.getModZ() != 0
                    || col < 0 || col >= width || row < 0 || row >= height) continue;
            result[row * width + col] = frame;
        }
        if (result[0] != first || Arrays.asList(result).contains(null)) return null;
        return result;
    }

    @EventHandler(ignoreCancelled = true, priority = EventPriority.HIGHEST)
    public void place(PlayerInteractAtEntityEvent event) {
        if (!(event.getRightClicked() instanceof ItemFrame first)) return;
        var player = event.getPlayer();
        var token = player.getInventory().getItem(event.getHand());
        if (token.getType() != Material.PAPER) return;
        String id = token.getPersistentDataContainer().get(key, PersistentDataType.STRING);
        if (id == null) return;
        event.setCancelled(true);
        if (player.getGameMode() == GameMode.SPECTATOR || player.getGameMode() == GameMode.ADVENTURE) return;
        try {
            byte[] image = read(WORLD, id);
            var frames = frames(first, image[0], image[1]);
            if (frames == null) {
                player.sendMessage(Style.note("Нужны пустые рамки " + image[0] + "×" + image[1]
                    + " на стене. Нажми на верхнюю левую."));
                return;
            }
            int[] ids = maps(id, image);
            for (int i = 0; i < frames.length; i++) {
                var map = ItemStack.of(Material.FILLED_MAP);
                int number = ids[i];
                map.editMeta(MapMeta.class, meta -> meta.setMapView(Bukkit.getMap(number)));
                frames[i].setItem(map, false);
                frames[i].setRotation(Rotation.NONE);
            }
            if (player.getGameMode() != GameMode.CREATIVE) token.subtract();
            player.sendMessage(Style.note("Картина размещена"));
        } catch (IOException | RuntimeException e) {
            plugin.getLogger().log(Level.WARNING, "Cannot place painting", e);
            player.sendMessage(Style.note("Не удалось разместить картину"));
        }
    }
}
