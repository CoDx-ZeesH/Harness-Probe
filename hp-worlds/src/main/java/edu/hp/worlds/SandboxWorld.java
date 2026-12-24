package edu.hp.worlds;

import java.util.Map;
import java.util.Objects;

public interface SandboxWorld {

    record ToolResult(
            boolean ok,
            String code,
            String message,
            Map<String, Object> payload
    ) {
        public ToolResult {
            Objects.requireNonNull(code, "code must not be null");
            Objects.requireNonNull(message, "message must not be null");
            payload = payload == null ? Map.of() : Map.copyOf(payload);
        }

        public static ToolResult ok(Map<String, Object> payload) {
            return new ToolResult(true, "OK", "ok", payload);
        }

        public static ToolResult error(String code, String message) {
            return new ToolResult(false, code, message, Map.of());
        }
    }

    String worldId();

    void reset(long seed);

    ToolResult execute(String toolName, Map<String, Object> args);

    String stateSnapshot();
}