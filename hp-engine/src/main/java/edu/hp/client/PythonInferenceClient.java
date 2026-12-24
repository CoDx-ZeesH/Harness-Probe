package edu.hp.client;

import edu.hp.client.InferenceApiModels.InferenceRequest;
import edu.hp.client.InferenceApiModels.InferenceResponse;

import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.Objects;

public final class PythonInferenceClient {

    private final URI generateUri;
    private final Duration timeout;
    private final HttpClient httpClient;

    public PythonInferenceClient(String baseUrl, Duration timeout) {
        Objects.requireNonNull(baseUrl, "baseUrl must not be null");
        this.timeout = Objects.requireNonNull(timeout, "timeout must not be null");
        String normalized = baseUrl.endsWith("/") ? baseUrl.substring(0, baseUrl.length() - 1) : baseUrl;
        this.generateUri = URI.create(normalized + "/generate");
        this.httpClient = HttpClient.newBuilder().connectTimeout(timeout).build();
    }

    public InferenceResponse generate(InferenceRequest request) {
        Objects.requireNonNull(request, "request must not be null");
        String jsonPayload = toJson(request);
        HttpRequest httpRequest = HttpRequest.newBuilder(generateUri)
                .timeout(timeout)
                .header("Content-Type", "application/json")
                .POST(HttpRequest.BodyPublishers.ofString(jsonPayload, StandardCharsets.UTF_8))
                .build();
        try {
            HttpResponse<String> response = httpClient.send(httpRequest, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
            if (response.statusCode() < 200 || response.statusCode() >= 300) {
                throw new InferenceClientException("Inference request failed with HTTP " + response.statusCode() + ": " + response.body(), response.statusCode());
            }
            return new InferenceResponse(extractTextField(response.body()));
        } catch (InterruptedException ex) {
            Thread.currentThread().interrupt();
            throw new InferenceClientException("Interrupted while calling inference service", ex);
        } catch (IOException ex) {
            throw new InferenceClientException("I/O error calling inference service", ex);
        }
    }

    private static String toJson(InferenceRequest request) {
        StringBuilder sb = new StringBuilder();
        sb.append("{\"model\":\"").append(escape(request.model())).append("\"");
        sb.append(",\"temperature\":").append(request.temperature());
        sb.append(",\"max_tokens\":").append(request.maxTokens());
        sb.append(",\"messages\":[");
        List<Map<String, String>> messages = request.messages();
        for (int i = 0; i < messages.size(); i++) {
            if (i > 0) { sb.append(','); }
            Map<String, String> msg = messages.get(i);
            sb.append("{\"role\":\"").append(escape(Objects.toString(msg.get("role"), "user"))).append("\"");
            sb.append(",\"content\":\"").append(escape(Objects.toString(msg.get("content"), ""))).append("\"}");
        }
        sb.append("]}");
        return sb.toString();
    }

    private static String extractTextField(String body) {
        if (body == null || body.isBlank()) {
            throw new InferenceClientException("Inference response body is empty");
        }
        String trimmed = body.trim();
        if (!trimmed.startsWith("{") || !trimmed.endsWith("}")) {
            throw new InferenceClientException("Inference response must be a JSON object, got: " + trimmed);
        }
        int keyIdx = trimmed.indexOf("\"text\"");
        if (keyIdx < 0) {
            throw new InferenceClientException("Inference response missing 'text' field");
        }
        int colonIdx = trimmed.indexOf(':', keyIdx + 6);
        if (colonIdx < 0) {
            throw new InferenceClientException("Malformed 'text' field in inference response");
        }
        int firstQuote = trimmed.indexOf('"', colonIdx + 1);
        if (firstQuote < 0) {
            throw new InferenceClientException("Missing quoted string value for 'text' field");
        }
        StringBuilder out = new StringBuilder();
        boolean escaping = false;
        boolean closed = false;
        for (int i = firstQuote + 1; i < trimmed.length(); i++) {
            char c = trimmed.charAt(i);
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
                closed = true;
                break;
            } else {
                out.append(c);
            }
        }
        if (escaping || !closed) {
            throw new InferenceClientException("Unterminated string value for 'text' field");
        }
        return out.toString();
    }

    private static String escape(String value) {
        StringBuilder sb = new StringBuilder(value.length());
        for (int i = 0; i < value.length(); i++) {
            char c = value.charAt(i);
            switch (c) {
                case '\\' -> sb.append("\\\\");
                case '"' -> sb.append("\\\"");
                case '\n' -> sb.append("\\n");
                case '\r' -> sb.append("\\r");
                case '\t' -> sb.append("\\t");
                default -> sb.append(c);
            }
        }
        return sb.toString();
    }
}
