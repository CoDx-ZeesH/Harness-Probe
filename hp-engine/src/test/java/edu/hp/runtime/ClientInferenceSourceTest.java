package edu.hp.runtime;

import com.sun.net.httpserver.HttpServer;
import edu.hp.client.PythonInferenceClient;
import edu.hp.contracts.Ct1Enums.ConfigId;
import edu.hp.gen.EpisodeGenerator;
import org.junit.jupiter.api.Test;

import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.time.Duration;

import static org.junit.jupiter.api.Assertions.assertEquals;

class ClientInferenceSourceTest {

    @Test
    void sendsRequestAndReturnsModelText() throws Exception {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/generate", exchange -> {
            byte[] body = "{\"text\":\"{\\\"type\\\":\\\"final\\\",\\\"content\\\":\\\"ok\\\"}\"}"
                    .getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().add("Content-Type", "application/json");
            exchange.sendResponseHeaders(200, body.length);
            try (OutputStream os = exchange.getResponseBody()) {
                os.write(body);
            }
        });
        server.createContext("/v1/generate", exchange -> {
            byte[] body = "{\"text\":\"{\\\"type\\\":\\\"final\\\",\\\"content\\\":\\\"ok\\\"}\"}"
                    .getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().add("Content-Type", "application/json");
            exchange.sendResponseHeaders(200, body.length);
            try (OutputStream os = exchange.getResponseBody()) {
                os.write(body);
            }
        });
        server.start();

        try {
            String baseUrl = "http://127.0.0.1:" + server.getAddress().getPort();
            PythonInferenceClient client = new PythonInferenceClient(baseUrl, Duration.ofSeconds(5));
            ClientInferenceSource source = new ClientInferenceSource(client, "local-stub");

            EpisodeGenerator.EpisodeSpec episode = new EpisodeGenerator().generateKvEpisode(42L, 0);
            String out = source.completeTurn(ConfigId.schema_B, episode, "put(key, value)");

            assertEquals("{\"type\":\"final\",\"content\":\"ok\"}", out);
        } finally {
            server.stop(0);
        }
    }
}
