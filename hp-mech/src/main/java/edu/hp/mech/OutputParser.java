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
            Map<String, Object> args = extractArgsObject(text);
            return new ParsedOutput(Kind.TOOL_CALL, tool, args, null, repaired);
        }

        throw new ParseException("Unsupported output type: " + type);
    }

    private static Map<String, Object> extractArgsObject(String json) {
        String obj = extractObjectField(json, "args");
        if (obj == null) {
            obj = extractObjectField(json, "arguments");
        }
        if (obj == null) {
            return Map.of();
        }
        String inner = obj.trim();
        if (inner.length() <= 2) {
            return Map.of();
        }
        inner = inner.substring(1, inner.length() - 1).trim();
        if (inner.isEmpty()) {
            return Map.of();
        }
        Map<String, Object> result = new LinkedHashMap<>();
        int i = 0;
        int n = inner.length();
        while (i < n) {
            while (i < n && Character.isWhitespace(inner.charAt(i))) { i++; }
            if (i >= n) { break; }
            if (inner.charAt(i) != '"' ) {
                throw new ParseException("Expected quoted argument key");
            }
            int[] keyEnd = new int[1];
            String key = readQuotedString(inner, i, keyEnd);
            i = keyEnd[0];
            while (i < n && Character.isWhitespace(inner.charAt(i))) { i++; }
            if (i >= n || inner.charAt(i) != ':') {
                throw new ParseException("Expected ':' after argument key: " + key);
            }
            i++;
            while (i < n && Character.isWhitespace(inner.charAt(i))) { i++; }
            if (i >= n) {
                throw new ParseException("Missing value for argument: " + key);
            }
            Object value;
            if (inner.charAt(i) == '"') {
                int[] valEnd = new int[1];
                value = readQuotedString(inner, i, valEnd);
                i = valEnd[0];
            } else {
                int start = i;
                int depth = 0;
                boolean inStr = false;
                boolean esc = false;
                while (i < n) {
                    char c = inner.charAt(i);
                    if (inStr) {
                        if (esc) { esc = false; }
                        else if (c == '\\') { esc = true; }
                        else if (c == '"') { inStr = false; }
                    } else {
                        if (c == '"') { inStr = true; }
                        else if (c == '{' || c == '[') { depth++; }
                        else if (c == '}' || c == ']') { depth--; }
                        else if (c == ',' && depth == 0) { break; }
                    }
                    i++;
                }
                String rawVal = inner.substring(start, i).trim();
                value = parseScalarOrRaw(rawVal);
            }
            result.put(key, value);
            while (i < n && Character.isWhitespace(inner.charAt(i))) { i++; }
            if (i < n && inner.charAt(i) == ',') { i++; }
        }
        return Map.copyOf(result);
    }

    private static Object parseScalarOrRaw(String rawVal) {
        if ("true".equals(rawVal)) { return Boolean.TRUE; }
        if ("false".equals(rawVal)) { return Boolean.FALSE; }
        if ("null".equals(rawVal)) { return null; }
        try {
            if (rawVal.contains(".") || rawVal.contains("e") || rawVal.contains("E")) {
                return Double.valueOf(rawVal);
            }
            return Long.valueOf(rawVal);
        } catch (NumberFormatException ignored) {
            return rawVal;
        }
    }

    private static String extractObjectField(String json, String field) {
        String key = "\"" + field + "\"";
        int keyIdx = json.indexOf(key);
        if (keyIdx < 0) { return null; }
        int colonIdx = json.indexOf(':', keyIdx + key.length());
        if (colonIdx < 0) { return null; }
        int i = colonIdx + 1;
        while (i < json.length() && Character.isWhitespace(json.charAt(i))) { i++; }
        if (i >= json.length() || json.charAt(i) != '{') { return null; }
        int start = i;
        int depth = 0;
        boolean inStr = false;
        boolean esc = false;
        for (; i < json.length(); i++) {
            char c = json.charAt(i);
            if (inStr) {
                if (esc) { esc = false; }
                else if (c == '\\') { esc = true; }
                else if (c == '"') { inStr = false; }
            } else {
                if (c == '"') { inStr = true; }
                else if (c == '{') { depth++; }
                else if (c == '}') {
                    depth--;
                    if (depth == 0) {
                        return json.substring(start, i + 1);
                    }
                }
            }
        }
        throw new ParseException("Unterminated object for field: " + field);
    }

    private static String readQuotedString(String s, int openQuoteIdx, int[] outNextIdx) {
        StringBuilder out = new StringBuilder();
        boolean escaping = false;
        int i = openQuoteIdx + 1;
        for (; i < s.length(); i++) {
            char c = s.charAt(i);
            if (escaping) {
                switch (c) {
                    case '\\' -> out.append('\\');
                    case '"' -> out.append('"');
                    case 'n' -> out.append('\n');
                    case 'r' -> out.append('\r');
                    case 't' -> out.append('\t');
                    default -> out.append(c);
                }
                escaping = false;
            } else if (c == '\\') {
                escaping = true;
            } else if (c == '"') {
                outNextIdx[0] = i + 1;
                return out.toString();
            } else {
                out.append(c);
            }
        }
        throw new ParseException("Unterminated string literal");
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
        if (keyIdx < 0) { return null; }
        int colonIdx = json.indexOf(':', keyIdx + key.length());
        if (colonIdx < 0) { return null; }
        int i = colonIdx + 1;
        while (i < json.length() && Character.isWhitespace(json.charAt(i))) { i++; }
        if (i >= json.length() || json.charAt(i) != '"') { return null; }
        return readQuotedString(json, i, new int[1]);
    }
}
