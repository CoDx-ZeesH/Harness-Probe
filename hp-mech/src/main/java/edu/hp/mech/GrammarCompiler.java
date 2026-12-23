package edu.hp.mech;

import edu.hp.contracts.Ct1Enums.State;

import java.util.List;
import java.util.Objects;
import java.util.stream.Collectors;

public final class GrammarCompiler {

    public record ConstraintSpec(
            State decodingState,
            String grammarKind,
            String grammar
    ) {
        public static ConstraintSpec none() {
            return new ConstraintSpec(State.A, "none", "");
        }
    }

    public ConstraintSpec compile(List<String> toolNames, State decodingState) {
        Objects.requireNonNull(toolNames, "toolNames must not be null");
        Objects.requireNonNull(decodingState, "decodingState must not be null");

        if (decodingState == State.A) {
            return ConstraintSpec.none();
        }

        String alternatives = toolNames.stream()
                .filter(Objects::nonNull)
                .map(String::trim)
                .filter(s -> !s.isEmpty())
                .distinct()
                .map(name -> "\"" + escapeGbnf(name) + "\"")
                .collect(Collectors.joining(" | "));

        if (alternatives.isEmpty()) {
            alternatives = "\"\"";
        }

        String gbnf = """
                root ::= call-msg | final-msg
                call-msg ::= "{\\"type\\":\\"call\\",\\"tool\\":" tool-name "}"
                final-msg ::= "{\\"type\\":\\"final\\",\\"content\\":string}"
                tool-name ::= %s
                string ::= "\\"" [^"\\\\]* "\\""
                """.formatted(alternatives).trim();

        return new ConstraintSpec(State.B, "gbnf", gbnf);
    }

    private static String escapeGbnf(String s) {
        return s.replace("\\", "\\\\").replace("\"", "\\\"");
    }
}