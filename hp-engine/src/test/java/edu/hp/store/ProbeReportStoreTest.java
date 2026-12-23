package edu.hp.store;

import edu.hp.probe.ProbeSuiteRunner.ProbeReport;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

class ProbeReportStoreTest {

    @TempDir
    Path tempDir;

    @Test
    void formatsAndAppendsJsonlReports(@TempDir Path dir) throws Exception {
        ProbeReportStore store = new ProbeReportStore();
        ProbeReport report = new ProbeReport(3, 2, 1, 1, 1, 1, List.of("snap1", "snap2", "PARSE_ERROR:x"));

        Path out = dir.resolve("reports.jsonl");
        store.appendJsonLine(out, "run-001", report);
        store.appendJsonLine(out, "run-002", report);

        List<String> lines = Files.readAllLines(out);
        assertEquals(2, lines.size());
        assertTrue(lines.get(0).contains("\"runId\":\"run-001\""));
        assertTrue(lines.get(1).contains("\"cacheHits\":1"));
    }
}