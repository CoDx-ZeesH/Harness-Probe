package edu.hp.runtime;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

class HarnessProbeCliTest {

    @Test
    void writesValidJsonlReportLine(@TempDir Path dir) throws Exception {
        Path out = dir.resolve("cli-smoke.jsonl");
        HarnessProbeCli.main(new String[]{"cli-test-run", out.toString()});

        List<String> lines = Files.readAllLines(out);
        assertEquals(1, lines.size());
        String line = lines.get(0);
        assertTrue(line.contains("\"runId\":\"cli-test-run\""));
        assertTrue(line.contains("\"totalCases\":4"));
        assertTrue(line.contains("\"parsedOk\":3"));
        assertTrue(line.contains("\"parseErrors\":1"));
        assertTrue(line.contains("\"cacheHits\":1"));
    }
}