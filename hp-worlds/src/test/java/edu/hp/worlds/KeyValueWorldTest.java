package edu.hp.worlds;

import org.junit.jupiter.api.Test;

import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class KeyValueWorldTest {

    @Test
    void supportsDeterministicResetAndCrudOperations() {
        KeyValueWorld world = new KeyValueWorld();
        world.reset(42L);
        String initialSnap = world.stateSnapshot();

        SandboxWorld.ToolResult putRes = world.execute("put", Map.of("key", "env", "value", "prod"));
        assertTrue(putRes.ok());

        SandboxWorld.ToolResult getRes = world.execute("get", Map.of("key", "env"));
        assertTrue(getRes.ok());
        assertEquals("prod", getRes.payload().get("value"));

        SandboxWorld.ToolResult delRes = world.execute("delete", Map.of("key", "env"));
        assertTrue(delRes.ok());
        assertEquals(Boolean.TRUE, delRes.payload().get("deleted"));

        SandboxWorld.ToolResult missing = world.execute("get", Map.of("key", "env"));
        assertFalse(missing.ok());
        assertEquals("NOT_FOUND", missing.code());

        world.reset(42L);
        assertEquals(initialSnap, world.stateSnapshot());
    }
}