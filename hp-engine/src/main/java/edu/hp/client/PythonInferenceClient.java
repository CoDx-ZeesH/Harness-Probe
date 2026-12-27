package edu.hp.client;

import edu.hp.client.InferenceApiModels.Constraint;
import edu.hp.client.InferenceApiModels.GbnfConstraint;
import edu.hp.client.InferenceApiModels.GenerateRequest;
import edu.hp.client.InferenceApiModels.GenerateResponse;
import edu.hp.client.InferenceApiModels.InferenceRequest;
import edu.hp.client.InferenceApiModels.InferenceResponse;
import edu.hp.client.InferenceApiModels.JsonSchemaConstraint;
import edu.hp.client.InferenceApiModels.Message;
import edu.hp.client.InferenceApiModels.NoConstraint;
import edu.hp.client.InferenceApiModels.Sampling;

import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import java.util.Locale;
import java.util.Objects;
import java.util.Set;
import java.util.UUID;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.Map;

public final class PythonInferenceClient {

    private static final String CONTRACT_VERSION = "1";
    private static final int MAX_CT3_RETRIES = 3;
    private static final Set<String> RETRYABLE_ERROR_CODES = Set.of("BUSY", "SERVER_UNREACHABLE", "TIMEOUT");
    private static final long[] CT3_RETRY_DELAY_MS = {1_000L, 4_000L, 16_000L};
    private static final Sampling DEFAULT_SAMPLING = new Sampling(0.0, 1.0, 0, 0L, 512);

    private final URI generateUri;
    private final String bearerToken;
    private final Duration timeout;
    private final int maxRetries;
    private final Duration retryBackoff;
    private final HttpClient httpClient;

    public PythonInferenceClient(String baseUrl, Duration timeout) {
        this(baseUrl, null, timeout, MAX_CT3_RETRIES, Duration.ofSeconds(1));
    }

    public PythonInferenceClient(
            String baseUrl,
            String bearerToken,
            Duration timeout,
            int maxRetries,
            Duration retryBackoff
    ) {
        Objects.requireNonNull(baseUrl, "baseUrl must not be null");
        this.timeout = Objects.requireNonNull(timeout, "timeout must not be null");
        this.retryBackoff = Objects.requireNonNull(retryBackoff, "retryBackoff must not be null");
        if (maxRetries < 0) {
            throw new IllegalArgumentException("maxRetries must be >= 0");
        }
        this.maxRetries = Math.min(maxRetries, MAX_CT3_RETRIES);
        this.bearerToken = (bearerToken == null || bearerToken.isBlank()) ? null : bearerToken.trim();

        String normalized = baseUrl.endsWith("/") ? baseUrl.substring(0, baseUrl.length() - 1) : baseUrl;
        String path = normalized.endsWith("/v1") ? "/generate" : "/v1/generate";
        this.generateUri = URI.create(normalized + path);
        this.httpClient = HttpClient.newBuilder().connectTimeout(timeout).build();
    }

    public InferenceResponse generate(InferenceRequest legacyRequest) {
        Objects.requireNonNull(legacyRequest, "legacyRequest must not be null");
        GenerateRequest req = legacyRequest.toGenerateRequest(UUID.randomUUID().toString(), DEFAULT_SAMPLING);
        return InferenceResponse.from(generateV1(req));
    }

    public GenerateResponse generateV1(GenerateRequest request) {
        Objects.requireNonNull(request, "request must not be null");
        String jsonPayload = toJson(request);

        int attempt = 0;
        while (true) {
            HttpRequest.Builder builder = HttpRequest.newBuilder(generateUri)
                    .timeout(timeout)
                    .header("Content-Type", "application/json")
                    .header("X-HP-Contract", CONTRACT_VERSION);

            if (bearerToken != null) {
                builder.header("Authorization", "Bearer " + bearerToken);
            }

            HttpRequest httpRequest = builder
                    .POST(HttpRequest.BodyPublishers.ofString(jsonPayload, StandardCharsets.UTF_8))
                    .build();

            try {
                HttpResponse<String> response = httpClient.send(
                        httpRequest,
                        HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8)
                );
                int status = response.statusCode();
                if (status >= 200 && status < 300) {
                    GenerateResponse parsed = parseGenerateResponse(response.body());
                    if ("error".equalsIgnoreCase(parsed.finishReason()) && attempt < maxRetries) {
                        sleepBackoff(attempt);
                        attempt++;
                        continue;
                    }
                    return parsed;
                }
                String errorCode = extractErrorCode(response.body());
                if (errorCode != null && RETRYABLE_ERROR_CODES.contains(errorCode) && attempt < maxRetries) {
                    sleepBackoff(attempt);
                    attempt++;
                    continue;
                }
                throw new InferenceClientException(
                        "Inference request failed with HTTP " + status + ": " + response.body(),
                        status
                );
            } catch (InterruptedException ex) {
                Thread.currentThread().interrupt();
                throw new InferenceClientException("Interrupted while calling inference service", ex);
            } catch (IOException ex) {
                if (attempt < maxRetries) {
                    sleepBackoff(attempt);
                    attempt++;
                    continue;
                }
                throw new InferenceClientException("I/O error calling inference service", ex);
            }
        }
    }

    private void sleepBackoff(int attempt) {
        int idx = Math.min(Math.max(attempt, 0), CT3_RETRY_DELAY_MS.length - 1);
        long delayMs = CT3_RETRY_DELAY_MS[idx];
        try {
            Thread.sleep(delayMs);
        } catch (InterruptedException ex) {
            Thread.currentThread().interrupt();
            throw new InferenceClientException("Interrupted during retry backoff", ex);
        }
    }

    static String toJson(GenerateRequest req) {
        StringBuilder sb = new StringBuilder(256);
        sb.append("{\"request_id\":\"").append(escape(req.requestId())).append('"');
        sb.append(",\"model_id\":\"").append(escape(req.modelId())).append('"');

        sb.append(",\"messages\":[");
        List<Message> msgs = req.messages();
        for (int i = 0; i < msgs.size(); i++) {
            if (i > 0) sb.append(',');
            Message m = msgs.get(i);
            sb.append("{\"role\":\"").append(escape(m.role())).append('"');
            sb.append(",\"content\":\"").append(escape(m.content())).append("\"}");
        }
        sb.append(']');

        sb.append(",\"constraint\":").append(constraintToJson(req.constraint()));

        Sampling s = req.sampling();
        sb.append(",\"sampling\":{")
                .append("\"temperature\":").append(s.temperature())
                .append(",\"top_p\":").append(s.topP())
                .append(",\"top_k\":").append(s.topK())
                .append(",\"seed\":").append(s.seed())
                .append(",\"max_tokens\":").append(s.maxTokens())
                .append('}');

        if (req.timeoutS() != null) {
            sb.append(",\"timeout_s\":").append(req.timeoutS());
        }
        sb.append('}');
        return sb.toString();
    }

    private static String constraintToJson(Constraint c) {
        return switch (c) {
            case NoConstraint ignored -> "{\"kind\":\"none\"}";
            case JsonSchemaConstraint j -> "{\"kind\":\"json_schema\",\"json_schema\":" + j.jsonSchemaJson() + "}";
            case GbnfConstraint g -> "{\"kind\":\"gbnf\",\"gbnf\":\"" + escape(g.gbnf()) + "\"}";
        };
    }

    static GenerateResponse parseGenerateResponse(String body) {
        Map<String, Object> obj = parseJsonObject(body, "Inference response");
        String text = asString(obj.get("text"));
        if (text == null) {
            throw new InferenceClientException("Inference response missing 'text' field");
        }
        String finishReason = asString(obj.get("finish_reason"));
        Integer promptTokens = asInteger(obj.get("prompt_tokens"));
        Integer completionTokens = asInteger(obj.get("completion_tokens"));
        Map<String, Object> timings = asObjectMap(obj.get("timings"));
        String fingerprint = asString(obj.get("server_fingerprint"));
        return new GenerateResponse(text, finishReason, promptTokens, completionTokens, timings, fingerprint);
    }

    private static String extractErrorCode(String body) {
        if (body == null || body.isBlank()) {
            return null;
        }
        try {
            Map<String, Object> obj = parseJsonObject(body, "Error envelope");
            Map<String, Object> errorObj = asObjectMap(obj.get("error"));
            String code = errorObj != null ? asString(errorObj.get("code")) : asString(obj.get("code"));
            return code == null ? null : code.trim().toUpperCase(Locale.ROOT);
        } catch (InferenceClientException ignored) {
            return null;
        }
    }

    @SuppressWarnings("unchecked")
    private static Map<String, Object> asObjectMap(Object value) {
        return (value instanceof Map<?, ?> m) ? (Map<String, Object>) m : Map.of();
    }

    private static String asString(Object value) {
        return (value instanceof String s) ? s : null;
    }

    private static Integer asInteger(Object value) {
        if (value instanceof Number n) {
            return n.intValue();
        }
        return null;
    }

    @SuppressWarnings("unchecked")
    private static Map<String, Object> parseJsonObject(String body, String label) {
        if (body == null || body.isBlank()) {
            throw new InferenceClientException(label + " body is empty");
        }
        Object parsed = new JsonParser(body).parseRootObject(label);
        return (Map<String, Object>) parsed;
    }

    private static String escape(String s) {
        if (s == null) return "";
        StringBuilder out = new StringBuilder(s.length() + 8);
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            switch (c) {
                case '"' -> out.append("\\\"");
                case '\\' -> out.append("\\\\");
                case '\n' -> out.append("\\n");
                case '\r' -> out.append("\\r");
                case '\t' -> out.append("\\t");
                default -> out.append(c);
            }
        }
        return out.toString();
    }

    private static final class JsonParser {
        private final String input;
        private int pos;

        JsonParser(String input) {
            this.input = input;
        }

        Map<String, Object> parseRootObject(String label) {
            skipWhitespace();
            if (pos >= input.length() || input.charAt(pos) != '{') {
                throw new InferenceClientException(label + " must be a JSON object");
            }
            Map<String, Object> obj = parseObject();
            skipWhitespace();
            if (pos != input.length()) {
                throw new InferenceClientException("Unexpected trailing content in " + label.toLowerCase());
            }
            return obj;
        }

        private Object parseValue() {
            skipWhitespace();
            if (pos >= input.length()) {
                throw new InferenceClientException("Unexpected end of JSON");
            }
            char c = input.charAt(pos);
            return switch (c) {
                case '{' -> parseObject();
                case '[' -> parseArray();
                case '"' -> parseString();
                case 't' -> parseLiteral("true", Boolean.TRUE);
                case 'f' -> parseLiteral("false", Boolean.FALSE);
                case 'n' -> parseLiteral("null", null);
                default -> parseNumber();
            };
        }

        private Map<String, Object> parseObject() {
            expect('{');
            Map<String, Object> map = new LinkedHashMap<>();
            skipWhitespace();
            if (peek('}')) {
                pos++;
                return map;
            }
            while (true) {
                String key = parseString();
                skipWhitespace();
                expect(':');
                Object val = parseValue();
                map.put(key, val);
                skipWhitespace();
                if (peek('}')) {
                    pos++;
                    break;
                }
                expect(',');
            }
            return map;
        }

        private List<Object> parseArray() {
            expect('[');
            List<Object> list = new ArrayList<>();
            skipWhitespace();
            if (peek(']')) {
                pos++;
                return list;
            }
            while (true) {
                list.add(parseValue());
                skipWhitespace();
                if (peek(']')) {
                    pos++;
                    break;
                }
                expect(',');
            }
            return list;
        }

        private String parseString() {
            expect('"');
            StringBuilder sb = new StringBuilder();
            while (pos < input.length()) {
                char c = input.charAt(pos++);
                if (c == '"') {
                    return sb.toString();
                }
                if (c == '\\') {
                    if (pos >= input.length()) {
                        throw new InferenceClientException("Unterminated escape in JSON string");
                    }
                    char esc = input.charAt(pos++);
                    switch (esc) {
                        case '"' -> sb.append('"');
                        case '\\' -> sb.append('\\');
                        case '/' -> sb.append('/');
                        case 'b' -> sb.append('\b');
                        case 'f' -> sb.append('\f');
                        case 'n' -> sb.append('\n');
                        case 'r' -> sb.append('\r');
                        case 't' -> sb.append('\t');
                        case 'u' -> {
                            if (pos + 4 > input.length()) {
                                throw new InferenceClientException("Invalid unicode escape in JSON");
                            }
                            sb.append((char) Integer.parseInt(input.substring(pos, pos + 4), 16));
                            pos += 4;
                        }
                        default -> throw new InferenceClientException("Invalid escape \\" + esc + " in JSON");
                    }
                } else {
                    sb.append(c);
                }
            }
            throw new InferenceClientException("Unterminated JSON string");
        }

        private Object parseLiteral(String literal, Object value) {
            if (!input.startsWith(literal, pos)) {
                throw new InferenceClientException("Invalid JSON literal at position " + pos);
            }
            pos += literal.length();
            return value;
        }

        private Number parseNumber() {
            int start = pos;
            if (peek('-')) pos++;
            while (pos < input.length() && Character.isDigit(input.charAt(pos))) pos++;
            boolean isFloat = false;
            if (pos < input.length() && input.charAt(pos) == '.') {
                isFloat = true;
                pos++;
                while (pos < input.length() && Character.isDigit(input.charAt(pos))) pos++;
            }
            if (pos < input.length() && (input.charAt(pos) == 'e' || input.charAt(pos) == 'E')) {
                isFloat = true;
                pos++;
                if (pos < input.length() && (input.charAt(pos) == '+' || input.charAt(pos) == '-')) pos++;
                while (pos < input.length() && Character.isDigit(input.charAt(pos))) pos++;
            }
            if (start == pos) {
                throw new InferenceClientException("Invalid JSON number at position " + pos);
            }
            String num = input.substring(start, pos);
            return isFloat ? Double.valueOf(num) : Long.valueOf(num);
        }

        private void skipWhitespace() {
            while (pos < input.length() && Character.isWhitespace(input.charAt(pos))) {
                pos++;
            }
        }

        private boolean peek(char expected) {
            return pos < input.length() && input.charAt(pos) == expected;
        }

        private void expect(char expected) {
            if (pos >= input.length() || input.charAt(pos) != expected) {
                throw new InferenceClientException("Expected '" + expected + "' at position " + pos);
            }
            pos++;
        }
    }
}