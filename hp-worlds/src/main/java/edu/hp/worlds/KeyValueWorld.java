package edu.hp.worlds;

import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.TreeMap;

public final class KeyValueWorld implements SandboxWorld {

    private final TreeMap<String, String> store = new TreeMap<>();
    private long currentSeed;

    @Override
    public String worldId() {
        return "kv_world_v1";
    }

    @Override
    public void reset(long seed) {
        this.currentSeed = seed;
        store.clear();
        store.put("seed", Long.toString(seed));
        store.put("status", "ready");
    }

    @Override
    public ToolResult execute(String toolName, Map<String, Object> args) {
        Objects.requireNonNull(toolName, "toolName must not be null");
        Map<String, Object> safeArgs = args == null ? Map.of() : args;

        return switch (toolName) {
            case "get" -> {
                String key = asString(safeArgs.get("key"));
                if (key == null || key.isBlank()) {
                    yield ToolResult.error("INVALID_ARGS", "missing 'key'");
                }
                if (!store.containsKey(key)) {
                    yield ToolResult.error("NOT_FOUND", "key not found: " + key);
                }
                yield ToolResult.ok(Map.of("key", key, "value", store.get(key)));
            }
            case "put" -> {
                String key = asString(safeArgs.get("key"));
                String value = asString(safeArgs.get("value"));
                if (key == null || key.isBlank() || value == null) {
                    yield ToolResult.error("INVALID_ARGS", "requires 'key' and 'value'");
                }
                store.put(key, value);
                yield ToolResult.ok(Map.of("key", key, "stored", true));
            }
            case "delete" -> {
                String key = asString(safeArgs.get("key"));
                if (key == null || key.isBlank()) {
                    yield ToolResult.error("INVALID_ARGS", "missing 'key'");
                }
                String removed = store.remove(key);
                yield ToolResult.ok(Map.of("key", key, "deleted", removed != null));
            }
            case "keys" -> ToolResult.ok(Map.of("keys", List.copyOf(store.keySet())));
            default -> ToolResult.error("UNKNOWN_TOOL", "unknown tool: " + toolName);
        };
    }

    @Override
    public String stateSnapshot() {
        StringBuilder sb = new StringBuilder();
        sb.append("seed=").append(currentSeed).append("|");
        store.forEach((k, v) -> sb.append(k).append("=").append(v).append(";"));
        return sb.toString();
    }

    private static String asString(Object value) {
        return value == null ? null : value.toString();
    }
}