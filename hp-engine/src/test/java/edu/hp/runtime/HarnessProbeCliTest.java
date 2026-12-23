package edu.hp.runtime;

import edu.hp.client.InferenceClientException;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.net.ServerSocket;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class HarnessProbeCliTest {

    @Test
    void writesValidJsonlReportLine(@TempDir Path dir) throws Exception {
        Path out = dir.resolve("cli-smoke.jsonl");
        HarnessProbeCli.main(new String[]{"cli-test-run", out.toString()});

        List<String> lines = Files.readAllLines(out, StandardCharsets.UTF_8);
        assertEquals(1, lines.size());
        String line = lines.get(0);
        assertTrue(line.contains("\"runId\":\"cli-test-run\""));
        assertTrue(line.contains("\"totalCases\":4"));
        assertTrue(line.contains("\"parsedOk\":3"));
        assertTrue(line.contains("\"parseErrors\":1"));
        assertTrue(line.contains("\"cacheHits\":1"));
    }

    @Test
    void liveWithoutBaseUrlThrowsIllegalArgumentException(@TempDir Path dir) {
        Path out = dir.resolve("cli-missing-url.jsonl");
        assertThrows(
                IllegalArgumentException.class,
                () -> HarnessProbeCli.main(new String[]{"cli-live-missing", out.toString(), "--live"})
        );
        assertFalse(Files.exists(out));
    }

    @Test
    void liveWithUnreachablePortPropagatesInferenceClientException(@TempDir Path dir) throws Exception {
        int closedPort;
        try (ServerSocket socket = new ServerSocket(0)) {
            socket.setReuseAddress(true);
            closedPort = socket.getLocalPort();
        }
        Path out = dir.resolve("cli-dead-port.jsonl");
        assertThrows(
                InferenceClientException.class,
                () -> HarnessProbeCli.main(new String[]{
                        "cli-live-dead",
                        out.toString(),
                        "--live",
                        "--base-url",
                        "http://127.0.0.1:" + closedPort,
                        "--timeout-sec",
                        "2"
                })
        );
        assertFalse(Files.exists(out));
    }
}
