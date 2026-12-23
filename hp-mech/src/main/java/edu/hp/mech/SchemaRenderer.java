package edu.hp.mech;

import edu.hp.contracts.Ct1Enums.State;

import java.util.List;
import java.util.Objects;
import java.util.StringJoiner;

public final class SchemaRenderer {

    public record ParamSpec(
            String name,
            String type,
            boolean required,
            List<String> enumValues
    ) {
        public ParamSpec {
            Objects.requireNonNull(name, "name must not be null");
            Objects.requireNonNull(type, "type must not be null");
            enumValues = enumValues == null ? List.of() : List.copyOf(enumValues);
        }
    }

    public record ToolSpec(
            String name,
            String description,
            List<ParamSpec> params
    ) {
        public ToolSpec {
            Objects.requireNonNull(name, "name must not be null");
            description = description == null ? "" : description;
            params = params == null ? List.of() : List.copyOf(params);
        }
    }

    public String render(ToolSpec tool, State schemaState) {
        Objects.requireNonNull(tool, "tool must not be null");
        Objects.requireNonNull(schemaState, "schemaState must not be null");
        return switch (schemaState) {
            case A -> renderSchemaA(tool);
            case B -> renderSchemaB(tool);
        };
    }

    private String renderSchemaA(ToolSpec tool) {
        StringBuilder sb = new StringBuilder();
        sb.append("Tool: ").append(tool.name()).append('\n');
        if (!tool.description().isBlank()) {
            sb.append("Description: ").append(tool.description()).append('\n');
        }
        sb.append("{\n  \"type\": \"object\",\n  \"properties\": {");
        for (int i = 0; i < tool.params().size(); i++) {
            ParamSpec p = tool.params().get(i);
            sb.append("\n    \"").append(escapeJson(p.name())).append("\": { \"type\": \"")
                    .append(escapeJson(p.type())).append("\"");
            if (!p.enumValues().isEmpty()) {
                sb.append(", \"enum\": [");
                for (int j = 0; j < p.enumValues().size(); j++) {
                    if (j > 0) sb.append(", ");
                    sb.append('"').append(escapeJson(p.enumValues().get(j))).append('"');
                }
                sb.append(']');
            }
            sb.append(" }");
            if (i + 1 < tool.params().size()) sb.append(',');
        }
        sb.append("\n  },\n  \"required\": [");
        List<String> requiredNames = tool.params().stream()
                .filter(ParamSpec::required)
                .map(p -> "\"" + escapeJson(p.name()) + "\"")
                .toList();
        sb.append(String.join(", ", requiredNames));
        sb.append("]\n}");
        return sb.toString();
    }

    private String renderSchemaB(ToolSpec tool) {
        StringJoiner params = new StringJoiner(", ");
        for (ParamSpec p : tool.params()) {
            String opt = p.required() ? "" : "?";
            String typeExpr = p.enumValues().isEmpty()
                    ? p.type()
                    : String.join(" | ", p.enumValues().stream().map(v -> "\"" + v + "\"").toList());
            params.add(p.name() + opt + ": " + typeExpr);
        }
        return tool.name() + "(" + params + "): object";
    }

    private static String escapeJson(String s) {
        return s.replace("\\", "\\\\").replace("\"", "\\\"");
    }
}