package ru.chank;

import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class SkinLinksTest {
    @Test void onlyDispatchesMineSkinIdsAndKnownModelsAsSelf() {
        String id = "0123456789abcdef0123456789abcdef";
        assertEquals("skin url \"https://minesk.in/" + id + "\" slim", SkinLinks.command(id, "slim"));
        assertTrue(SkinLinks.command(id, "classic").endsWith(" classic"));
        assertThrows(IllegalArgumentException.class, () -> SkinLinks.command("https://example.org", "slim"));
        assertThrows(IllegalArgumentException.class, () -> SkinLinks.command(id, "classic other"));
    }
}
