package ru.chank;

import com.google.gson.JsonObject;
import org.bukkit.Bukkit;
import org.popcraft.chunky.Chunky;
import org.popcraft.chunky.GenerationTask;
import org.popcraft.chunky.Selection;
import org.popcraft.chunky.api.ChunkyAPI;
import org.popcraft.chunky.api.event.task.GenerationCompleteEvent;
import org.popcraft.chunky.util.Input;
import org.popcraft.chunky.util.Parameter;

import java.util.Locale;
import java.util.Set;
import java.util.concurrent.atomic.AtomicReference;
import java.util.function.Consumer;

/**
 * Adapter for the pinned Chunky Paper release. Control and snapshots run on the
 * main thread. A Chunky worker can publish an immutable completion event.
 */
final class PreGeneration implements AutoCloseable {
    private static final Set<String> WORLDS = Set.of("overworld", "the_nether", "the_end");
    private static final Set<String> SHAPES = Set.of("circle", "square", "rectangle");
    private final Chunky chunky;
    private final ChunkyAPI api;
    private final AtomicReference<GenerationCompleteEvent> finished = new AtomicReference<>();
    private volatile String world = "";
    private final Consumer<GenerationCompleteEvent> listener = event -> {
        if (event.world().equals(world)) finished.set(event);
    };
    private String lastId = "", error = "", state = "idle", notice = "";
    private GenerationTask owned;
    private long count;
    private float percent;

    PreGeneration() {
        var services = Bukkit.getServicesManager();
        chunky = services.load(Chunky.class);
        api = services.load(ChunkyAPI.class);
        if (chunky == null || api == null || api.version() != 0)
            throw new IllegalStateException("Нет совместимого API Chunky");
        api.onGenerationComplete(listener);
    }

    @Override public void close() {
        api.removeListener(listener);
    }

    record Area(String key, String shape, int x, int z, int rx, int rz, int limit) {
        static Area read(JsonObject job) {
            var dimension = job.get("dimension").getAsString();
            var shape = job.get("shape").getAsString();
            int x = job.get("x").getAsInt(), z = job.get("z").getAsInt();
            int rx = job.get("radius").getAsInt();
            int rz = shape.equals("rectangle") ? job.get("radiusZ").getAsInt() : rx;
            int limit = job.get("limit").getAsInt();
            if (!WORLDS.contains(dimension) || !SHAPES.contains(shape)
                    || rx < 16 || rz < 16 || rx > 10000 || rz > 10000
                    || Math.abs((long)x) + rx > 29999984 || Math.abs((long)z) + rz > 29999984
                    || limit < 1 || limit > 100)
                throw new IllegalArgumentException("Проверь параметры области");
            return new Area("minecraft:" + dimension, shape, x, z, rx, rz, limit);
        }

        boolean matches(GenerationTask task) {
            var s = task.getSelection();
            return matches(s.world().getName(), s.shape(), s.centerX(), s.centerZ(), s.radiusX(), s.radiusZ());
        }

        void verify(GenerationTask task) {
            if (!matches(task)) throw new IllegalStateException("В Chunky сохранена другая область");
        }

        boolean matches(String dimension, String kind, double cx, double cz, double sx, double sz) {
            // Chunky 1.5.123 keeps an earlier rectangle's radius-z when it saves
            // a circle/square in the same dimension. Only rectangles have two radii.
            return key.equals(dimension) && shape.equals(kind) && cx == x && cz == z
                    && sx == rx && (!shape.equals("rectangle") || sz == rz);
        }
    }

    void accept(JsonObject job) {
        var id = job.get("id").getAsString();
        if (id.equals(lastId)) return;
        lastId = id;
        error = "";
        notice = "";
        try {
            var a = Area.read(job);
            var active = chunky.getGenerationTasks();
            var selected = Input.tryWorld(chunky, a.key).orElseThrow(
                () -> new IllegalStateException("Измерение не загружено"));
            var task = active.get(a.key);
            var op = job.get("op").getAsString();
            if ("start".equals(op) || "resume".equals(op)) {
                if (!active.isEmpty()) throw new IllegalStateException("Chunky уже работает");
                finished.set(null);
                var previous = chunky.getTaskLoader().loadTask(selected).filter(t -> !t.isCancelled());
                if ("start".equals(op) && previous.isPresent())
                    throw new IllegalStateException("В измерении уже есть сохранённая задача Chunky");
                if ("resume".equals(op) && previous.isEmpty())
                    throw new IllegalStateException("В Chunky нет сохранённой задачи");
                previous.ifPresent(a::verify);
                // API v0 cannot set a limit before scheduling, or correct stale
                // radius-z on resume. Recreate the selection through the pinned
                // Chunky service and retain its native progress, pattern and clock.
                var pattern = previous.map(t -> t.getSelection().pattern()).orElse(Parameter.of("spiral"));
                var selection = Selection.builder(chunky, selected).shape(a.shape).center(a.x, a.z)
                    .radiusX(a.rx).radiusZ(a.rz).pattern(pattern).rateLimit(a.limit).build();
                var next = previous.map(t -> new GenerationTask(chunky, selection, t.getCount(), t.getTotalTime(), false))
                    .orElseGet(() -> new GenerationTask(chunky, selection));
                next.getRateLimiter().setLimit(a.limit);
                if (active.putIfAbsent(a.key, next) != null)
                    throw new IllegalStateException("Chunky уже работает");
                world = a.key;
                try {
                    chunky.getTaskLoader().saveTask(next);
                    chunky.getScheduler().runTask(next);
                } catch (RuntimeException ex) {
                    active.remove(a.key, next);
                    throw ex;
                }
                owned = next;
                count = next.getCount();
                percent = 0;
                state = "running";
            } else if ("pause".equals(op)) {
                if (task == null || task != owned) throw new IllegalStateException("Активная задача изменилась");
                a.verify(task);
                if (!api.pauseTask(a.key)) throw new IllegalStateException("Не удалось приостановить Chunky");
                state = "pausing";
            } else if ("cancel".equals(op)) {
                if (task != null) {
                    if (task != owned) throw new IllegalStateException("Активная задача изменилась");
                    a.verify(task);
                    if (!api.cancelTask(a.key)) throw new IllegalStateException("Не удалось отменить задачу");
                    state = "cancelling";
                } else {
                    // cancelTask on the API itself only handles running tasks.
                    var saved = chunky.getTaskLoader().loadTask(selected).filter(t -> !t.isCancelled());
                    if (saved.isPresent()) {
                        if (a.matches(saved.get())) {
                            count = saved.get().getCount();
                            chunky.getTaskLoader().cancelTask(selected);
                        } else {
                            // The old job no longer exists. Never delete its replacement.
                            notice = "Задача панели снята. Другая область Chunky оставлена без изменений.";
                        }
                    }
                    finished.set(null);
                    world = a.key;
                    state = "cancelled";
                }
            } else throw new IllegalArgumentException("Неизвестная операция Chunky");
        } catch (RuntimeException ex) {
            error = ex.getMessage() == null ? "Ошибка Chunky" : ex.getMessage();
        }
    }

    JsonObject snapshot() {
        var data = new JsonObject();
        var event = finished.getAndSet(null);
        if (event != null && event.world().equals(world)) {
            state = event.reason().name().toLowerCase(Locale.ROOT);
            count = event.chunks();
            if ("completed".equals(state)) percent = 100;
        }
        var tasks = chunky.getGenerationTasks();
        var task = tasks.get(world);
        if (task != null && task == owned) {
            var progress = task.getProgress();
            count = progress.getChunkCount();
            percent = progress.getPercentComplete();
            if (Double.isFinite(progress.getRate())) data.addProperty("rate", progress.getRate());
            data.addProperty("eta", progress.getHours() * 3600 + progress.getMinutes() * 60 + progress.getSeconds());
        }
        boolean active = task != null && task == owned;
        if (!active && !state.equals("running")) owned = null;
        data.addProperty("active", active);
        data.addProperty("external", tasks.size() > (active ? 1 : 0));
        data.addProperty("id", lastId);
        data.addProperty("error", error);
        data.addProperty("notice", notice);
        data.addProperty("state", state);
        data.addProperty("chunks", count);
        data.addProperty("percent", Float.isFinite(percent) ? percent : 0);
        return data;
    }
}
