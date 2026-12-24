package edu.hp.store;

import edu.hp.probe.ProbeSuiteRunner.ProbeReport;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Objects;

public final class ProbeReportStore {

    public String toJsonLine(String runId, ProbeReport report) {
        Objects.requireNonNull(runId, "runId must not be null");
        Objects.requireNonNull(report, "report must not be null");

        return "{\"runId\":\"" + escapeJson(runId) + "\""
                + ",\"totalCases\":" + report.totalCases()
                + ",\"parsedOk\":" + report.parsedOk()
                + ",\"parseErrors\":" + report.parseErrors()
                + ",\"toolCalls\":" + report.toolCalls()
                + ",\"finalAnswers\":" + report.finalAnswers()
                + ",\"cacheHits\":" + report.cacheHits()
                + ",\"snapshotCount\":" + report.snapshots().size()
                + "}";
    }

    public void appendJsonLine(Path file, String runId, ProbeReport report) throws IOException {
        Objects.requireNonNull(file, "file must not be null");
        Path parent = file.getParent();
        if (parent != null) {
            Files.createDirectories(parent);
        }
        String line = toJsonLine(runId, report) + System.lineSeparator();
        Files.writeString(
                file,
                line,
                StandardCharsets.UTF_8,
                java.nio.file.StandardOpenOption.CREATE,
                java.nio.file.StandardOpenOption.APPEND
        );
    }

    private static String escapeJson(String value) {
        StringBuilder sb = new StringBuilder(value.length());
        for (int i = 0; i < value.length(); i++) {
            char c = value.charAt(i);
            switch (c) {
                case '\\' -> sb.append("\\\\");
                case '"' -> sb.append("\\\"");
                case '\b' -> sb.append("\\b");
                case '\f' -> sb.append("\\f");
                case '\n' -> sb.append("\\n");
                case '\r' -> sb.append("\\r");
                case '\t' -> sb.append("\\t");
                default -> {
                    if (c < 0x20) {
                        sb.append(String.format("\\u%04x", (int) c));
                    } else {
                        sb.append(c);
                    }
                }
            }
        }
        return sb.toString();
    }
}