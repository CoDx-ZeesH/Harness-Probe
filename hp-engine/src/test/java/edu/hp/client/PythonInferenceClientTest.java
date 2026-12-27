package edu.hp.client;

import com.sun.net.httpserver.HttpServer;
import edu.hp.client.InferenceApiModels.InferenceRequest;
import edu.hp.client.InferenceApiModels.InferenceResponse;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

import java.io.IOException;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicInteger;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class PythonInferenceClientTest {

    private static InferenceRequest sampleRequest() {
        return new InferenceRequest(
                "test-model",
                List.of(Map.of("role", "user", "content", "hello")),
                0.0,
                128
        );
    }

    private static HttpServer startServer(int statusCode, String body) throws IOException {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
        server.createContext("/generate", exchange -> {
            try (OutputStream os = exchange.getResponseBody()) {
                exchange.getResponseHeaders().add("Content-Type", "application/json; charset=utf-8");
                exchange.sendResponseHeaders(statusCode, bytes.length);
                os.write(bytes);
            }
        });
        server.createContext("/v1/generate", exchange -> {
            try (OutputStream os = exchange.getResponseBody()) {
                exchange.getResponseHeaders().add("Content-Type", "application/json; charset=utf-8");
                exchange.sendResponseHeaders(statusCode, bytes.length);
                os.write(bytes);
            }
        });
        server.start();
        return server;
    }

    @ParameterizedTest
    @ValueSource(ints = {400, 404, 500, 503})
    void non2xxStatusThrowsInferenceClientException(int status) throws Exception {
        HttpServer server = startServer(status, "{\"error\":\"boom\"}");
        try {
            String baseUrl = "http://127.0.0.1:" + server.getAddress().getPort();
            PythonInferenceClient client = new PythonInferenceClient(baseUrl, Duration.ofSeconds(5));
            InferenceClientException ex = assertThrows(
                    InferenceClientException.class,
                    () -> client.generate(sampleRequest())
            );
            assertTrue(ex.getMessage().contains(Integer.toString(status)),
                    "Expected status in message, got: " + ex.getMessage());
        } finally {
            server.stop(0);
        }
    }

    @Test
    void decodesEscapedJsonControlSequencesInText() throws Exception {
        String jsonBody = "{\"text\":\"line1\\nline2\\t\\\"quoted\\\"\\\\slash\",\"model\":\"test-model\"}";
        HttpServer server = startServer(200, jsonBody);
        try {
            String baseUrl = "http://127.0.0.1:" + server.getAddress().getPort();
            PythonInferenceClient client = new PythonInferenceClient(baseUrl, Duration.ofSeconds(5));
            InferenceResponse response = client.generate(sampleRequest());
            assertEquals("line1\nline2\t\"quoted\"\\slash", response.text());
        } finally {
            server.stop(0);
        }
    }

    @ParameterizedTest
    @ValueSource(strings = {"", "{", "not-json", "[]"})
    void malformedOrEmptyBodyThrowsInferenceClientException(String body) throws Exception {
        HttpServer server = startServer(200, body);
        try {
            String baseUrl = "http://127.0.0.1:" + server.getAddress().getPort();
            PythonInferenceClient client = new PythonInferenceClient(baseUrl, Duration.ofSeconds(5));
            assertThrows(
                    InferenceClientException.class,
                    () -> client.generate(sampleRequest())
            );
        } finally {
            server.stop(0);
        }
    }

    @Test
    void unreachableLoopbackPortThrowsInferenceClientException() throws Exception {
        int closedPort;
        try (ServerSocket socket = new ServerSocket(0)) {
            socket.setReuseAddress(true);
            closedPort = socket.getLocalPort();
        }
        PythonInferenceClient client = new PythonInferenceClient(
                "http://127.0.0.1:" + closedPort,
                Duration.ofSeconds(2)
        );
        assertThrows(
                InferenceClientException.class,
                () -> client.generate(sampleRequest())
        );
    }

    @Test
    void retriesOnErrorEnvelopeCodesUpToThreeTimes() throws Exception {
        AtomicInteger calls = new AtomicInteger();
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/generate", exchange -> {
            int n = calls.incrementAndGet();
            int status = (n <= 3) ? 503 : 200;
            String body = (n <= 3)
                    ? "{\"error\":{\"code\":\"busy\",\"message\":\"overloaded\"}}"
                    : "{\"text\":\"ok\",\"finish_reason\":\"stop\",\"prompt_tokens\":3,\"completion_tokens\":1,\"timings\":{\"ttft_ms\":12},\"server_fingerprint\":\"fp-1\"}";
            byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().add("Content-Type", "application/json; charset=utf-8");
            exchange.sendResponseHeaders(status, bytes.length);
            try (OutputStream os = exchange.getResponseBody()) {
                os.write(bytes);
            }
        });
        server.start();
        try {
            String baseUrl = "http://127.0.0.1:" + server.getAddress().getPort();
            PythonInferenceClient client = new PythonInferenceClient(baseUrl, Duration.ofSeconds(5));
            InferenceResponse response = client.generate(sampleRequest());
            assertEquals("ok", response.text());
            assertEquals(4, calls.get());
        } finally {
            server.stop(0);
        }
    }

    @Test
    void doesNotRetryNonRetryableErrorCode() throws Exception {
        AtomicInteger calls = new AtomicInteger();
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/generate", exchange -> {
            calls.incrementAndGet();
            byte[] bytes = "{\"error\":{\"code\":\"INVALID_REQUEST\",\"message\":\"bad schema\"}}"
                    .getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().add("Content-Type", "application/json; charset=utf-8");
            exchange.sendResponseHeaders(400, bytes.length);
            try (OutputStream os = exchange.getResponseBody()) {
                os.write(bytes);
            }
        });
        server.start();
        try {
            String baseUrl = "http://127.0.0.1:" + server.getAddress().getPort();
            PythonInferenceClient client = new PythonInferenceClient(baseUrl, Duration.ofSeconds(5));
            assertThrows(InferenceClientException.class, () -> client.generate(sampleRequest()));
            assertEquals(1, calls.get());
        } finally {
            server.stop(0);
        }
    }

    @Test
    void retries200ResponseWhenFinishReasonIsError() throws Exception {
        AtomicInteger calls = new AtomicInteger();
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/generate", exchange -> {
            int n = calls.incrementAndGet();
            String body = (n == 1)
                    ? "{\"text\":\"\",\"finish_reason\":\"error\"}"
                    : "{\"text\":\"recovered\",\"finish_reason\":\"stop\",\"timings\":{\"total_ms\":45}}";
            byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().add("Content-Type", "application/json; charset=utf-8");
            exchange.sendResponseHeaders(200, bytes.length);
            try (OutputStream os = exchange.getResponseBody()) {
                os.write(bytes);
            }
        });
        server.start();
        try {
            String baseUrl = "http://127.0.0.1:" + server.getAddress().getPort();
            PythonInferenceClient client = new PythonInferenceClient(baseUrl, Duration.ofSeconds(5));
            InferenceResponse response = client.generate(sampleRequest());
            assertEquals("recovered", response.text());
            assertEquals(2, calls.get());
        } finally {
            server.stop(0);
        }
    }
}