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
}
