package edu.hp.mech;

import edu.hp.contracts.Ct1Enums.State;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Objects;

public final class OutputParser {

    public enum Kind {
        TOOL_CALL,
        FINAL_ANSWER
    }

    public record ParsedOutput(
            Kind kind,
            String toolName,
            Map<String, Object> arguments,
            String finalText,
            boolean repaired
    ) {}

    public static final class ParseException extends RuntimeException {
        public ParseException(String message) {
            super(message);
        }
    }

    public ParsedOutput parse(String rawOutput, State parserState) {
        Objects.requireNonNull(rawOutput, "rawOutput must not be null");
        Objects.requireNonNull(parserState, "parserState must not be null");

        String text = rawOutput.trim();
        boolean repaired = false;

        if (parserState == State.B) {
            String unfenced = stripCodeFence(text);
            if (!unfenced.equals(text)) {
                text = unfenced.trim();
                repaired = true;
            }
            String detrailed = removeTrailingCommas(text);
            if (!detrailed.equals(text)) {
                text = detrailed.trim();
                repaired = true;
            }
        }

        if (!text.startsWith("{") || !text.endsWith("}")) {
            throw new ParseException("Output must be a JSON object");
        }

        String type = extractStringField(text, "type");
        if ("final".equals(type)) {
            String content = extractStringField(text, "content");
            if (content == null) {
                throw new ParseException("Missing 'content' for final output");
            }
            return new ParsedOutput(Kind.FINAL_ANSWER, null, Map.of(), content, repaired);
        }

        if ("call".equals(type)) {
            String tool = extractStringField(text, "tool");
            if (tool == null || tool.isBlank()) {
                throw new ParseException("Missing 'tool' for call output");
            }
            Map<String, Object> args = new LinkedHashMap<>();
            return new ParsedOutput(Kind.TOOL_CALL, tool, args, null, repaired);
        }

        throw new ParseException("Unsupported output type: " + type);
    }

    private static String stripCodeFence(String text) {
        if (text.startsWith("```")) {
            int firstNewline = text.indexOf('\n');
            int lastFence = text.lastIndexOf("```");
            if (firstNewline > 0 && lastFence > firstNewline) {
                return text.substring(firstNewline + 1, lastFence);
            }
        }
        return text;
    }

    private static String removeTrailingCommas(String text) {
        return text.replaceAll(",\\s*([}\\]])", "$1");
    }

    private static String extractStringField(String json, String field) {
        String key = "\"" + field + "\"";
        int keyIdx = json.indexOf(key);
        if (keyIdx < 0) return null;
        int colonIdx = json.indexOf(':', keyIdx + key.length());
        if (colonIdx < 0) return null;
        int firstQuote = json.indexOf('"', colonIdx + 1);
        if (firstQuote < 0) return null;
        int secondQuote = json.indexOf('"', firstQuote + 1);
        if (secondQuote < 0) return null;
        return json.substring(firstQuote + 1, secondQuote);
    }
}