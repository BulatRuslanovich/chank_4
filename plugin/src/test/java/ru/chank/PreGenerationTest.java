package ru.chank;

import com.google.gson.JsonObject;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

final class PreGenerationTest {
    private static JsonObject request(String shape) {
        var job = new JsonObject();
        job.addProperty("shape", shape);
        job.addProperty("dimension", "overworld");
        job.addProperty("x", -48);
        job.addProperty("z", 8);
        job.addProperty("radius", 512);
        job.addProperty("radiusZ", 128);
        job.addProperty("limit", 5);
        return job;
    }

    @Test void previousRectangleDoesNotChangeCircleOrSquare() {
        for (var shape : new String[]{"circle", "square"}) {
            var area = PreGeneration.Area.read(request(shape));
            assertEquals(512, area.rz());
            assertTrue(area.matches("minecraft:overworld", shape, -48, 8, 512, 128));
            assertFalse(area.matches("minecraft:the_end", shape, -48, 8, 512, 128));
            assertFalse(area.matches("minecraft:overworld", shape, -48, 8, 128, 128));
        }
    }

    @Test void rectanglesVerifyBothRadiiAndCenter() {
        var area = PreGeneration.Area.read(request("rectangle"));
        assertEquals(128, area.rz());
        assertTrue(area.matches("minecraft:overworld", "rectangle", -48, 8, 512, 128));
        assertFalse(area.matches("minecraft:overworld", "rectangle", -48, 8, 512, 129));
        assertFalse(area.matches("minecraft:overworld", "rectangle", -49, 8, 512, 128));
    }

    @Test void circleChecksTheRealZExtentWhenTheUnusedRadiusIsSmaller() {
        var job = request("circle");
        job.addProperty("z", 29999700);
        assertThrows(IllegalArgumentException.class, () -> PreGeneration.Area.read(job));
    }

    @Test void invalidSelectionsAreRejectedEvenIfPanelValidationChanges() {
        var job = request("circle");
        job.addProperty("x", Integer.MIN_VALUE);
        assertThrows(IllegalArgumentException.class, () -> PreGeneration.Area.read(job));
        assertThrows(IllegalArgumentException.class, () -> PreGeneration.Area.read(request("invalid")));
        var unlimited = request("square");
        unlimited.addProperty("limit", 0);
        assertThrows(IllegalArgumentException.class, () -> PreGeneration.Area.read(unlimited));
    }
}
