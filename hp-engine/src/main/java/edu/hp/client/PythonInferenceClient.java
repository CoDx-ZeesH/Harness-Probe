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
import java.util.Objects;
import java.util.Set;
import java.util.UUID;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public final class PythonInferenceClient {

    private static final String CONTRACT_VERSION = "1";
    private static final Set<Integer> RETRYABLE_STATUS = Set.of(408, 429, 502, 503, 504);
    private static final Sampling DEFAULT_SAMPLING = new Sampling(0.0, 1.0, 0, 0L, 512);

    private final URI generateUri;
    private final String bearerToken;
    private final Duration timeout;
    private final int maxRetries;
    private final Duration retryBackoff;
    private final HttpClient httpClient;

    public PythonInferenceClient(String baseUrl, Duration timeout) {
        this(baseUrl, null, timeout, 2, Duration.ofMillis(200));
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
        this.maxRetries = maxRetries;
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
                    return parseGenerateResponse(response.body());
                }
                if (RETRYABLE_STATUS.contains(status) && attempt < maxRetries) {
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
        long delayMs = retryBackoff.toMillis() * (1L << Math.min(attempt, 4));
        try {
            Thread.sleep(Math.max(50L, delayMs));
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
        if (body == null || body.isBlank()) {
            throw new InferenceClientException("Inference response body is empty");
        }
        String trimmed = body.trim();
        if (!trimmed.startsWith("{") || !trimmed.endsWith("}")) {
            throw new InferenceClientException("Inference response must be a JSON object");
        }
        String text = extractJsonString(trimmed, "text");
        if (text == null) {
            throw new InferenceClientException("Inference response missing 'text' field");
        }
        String finishReason = extractJsonString(trimmed, "finish_reason");
        Integer promptTokens = extractJsonInt(trimmed, "prompt_tokens");
        Integer completionTokens = extractJsonInt(trimmed, "completion_tokens");
        String fingerprint = extractJsonString(trimmed, "server_fingerprint");
        return new GenerateResponse(text, finishReason, promptTokens, completionTokens, fingerprint);
    }

    private static String extractJsonString(String json, String key) {
        Pattern p = Pattern.compile("\"" + Pattern.quote(key) + "\"\\s*:\\s*\"((?:\\\\.|[^\"\\\\])*)\"");
        Matcher m = p.matcher(json);
        return m.find() ? unescape(m.group(1)) : null;
    }

    private static Integer extractJsonInt(String json, String key) {
        Pattern p = Pattern.compile("\"" + Pattern.quote(key) + "\"\\s*:\\s*(-?\\d+)");
        Matcher m = p.matcher(json);
        return m.find() ? Integer.valueOf(m.group(1)) : null;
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

    private static String unescape(String s) {
        StringBuilder out = new StringBuilder(s.length());
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c == '\\' && i + 1 < s.length()) {
                char next = s.charAt(++i);
                switch (next) {
                    case '"' -> out.append('"');
                    case '\\' -> out.append('\\');
                    case 'n' -> out.append('\n');
                    case 'r' -> out.append('\r');
                    case 't' -> out.append('\t');
                    default -> out.append(next);
                }
            } else {
                out.append(c);
            }
        }
        return out.toString();
    }
}