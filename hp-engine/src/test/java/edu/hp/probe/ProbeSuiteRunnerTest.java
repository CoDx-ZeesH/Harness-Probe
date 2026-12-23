package edu.hp.probe;

import edu.hp.bench.ood.OodProbeSpec;
import edu.hp.cache.RolloutCache;
import edu.hp.contracts.Ct1Enums.ConfigId;
import edu.hp.gen.EpisodeGenerator;
import edu.hp.mech.SchemaRenderer;
import edu.hp.rollout.EpisodeRunner;
import edu.hp.worlds.KeyValueWorld;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

class ProbeSuiteRunnerTest {

    @Test
    void aggregatesProbeMetricsAliasesErrorsAndCacheHits() {
        RolloutCache cache = new RolloutCache(16);
        ProbeSuiteRunner suite = new ProbeSuiteRunner(
                new EpisodeGenerator(),
                new EpisodeRunner(),
                cache
        );

        OodProbeSpec renameSpec = new OodProbeSpec(
                "ood-kv-alias",
                "tool_rename",
                ConfigId.schema_B,
                List.of("set_kv"),
                Map.of("set_kv", "put")
        );

        List<SchemaRenderer.ToolSpec> specs = List.of(
                new SchemaRenderer.ToolSpec("put", "Stores key/value", List.of())
        );

        ProbeSuiteRunner.ProbeCase c1 = new ProbeSuiteRunner.ProbeCase(
                ConfigId.schema_B,
                renameSpec,
                0,
                "{\"type\":\"call\",\"tool\":\"set_kv\"}"
        );
        ProbeSuiteRunner.ProbeCase c2 = new ProbeSuiteRunner.ProbeCase(
                ConfigId.schema_B,
                renameSpec,
                0,
                "{\"type\":\"call\",\"tool\":\"set_kv\"}"
        );
        ProbeSuiteRunner.ProbeCase c3 = new ProbeSuiteRunner.ProbeCase(
                ConfigId.schema_B,
                null,
                1,
                "not-json"
        );
        ProbeSuiteRunner.ProbeCase c4 = new ProbeSuiteRunner.ProbeCase(
                ConfigId.schema_B,
                null,
                2,
                "{\"type\":\"final\",\"content\":\"done\"}"
        );

        ProbeSuiteRunner.ProbeReport report = suite.runSuite(
                123L,
                KeyValueWorld::new,
                specs,
                List.of(c1, c2, c3, c4)
        );

        assertEquals(4, report.totalCases());
        assertEquals(3, report.parsedOk());
        assertEquals(1, report.parseErrors());
        assertEquals(2, report.toolCalls());
        assertEquals(1, report.finalAnswers());
        assertEquals(1, report.cacheHits());
        assertTrue(report.snapshots().get(0).contains("status=ready;"));
    }

    @Test
    void isolatesCacheEntriesAcrossDifferentOodSpecs() {
        RolloutCache cache = new RolloutCache(16);
        ProbeSuiteRunner suite = new ProbeSuiteRunner(
                new EpisodeGenerator(),
                new EpisodeRunner(),
                cache
        );

        OodProbeSpec specPut = new OodProbeSpec(
                "ood-kv-put",
                "tool_rename",
                ConfigId.schema_B,
                List.of("alias_tool"),
                Map.of("alias_tool", "put")
        );
        OodProbeSpec specDelete = new OodProbeSpec(
                "ood-kv-delete",
                "tool_rename",
                ConfigId.schema_B,
                List.of("alias_tool"),
                Map.of("alias_tool", "delete")
        );

        List<SchemaRenderer.ToolSpec> specs = List.of(
                new SchemaRenderer.ToolSpec("put", "Stores key/value", List.of()),
                new SchemaRenderer.ToolSpec("delete", "Deletes key", List.of())
        );

        String raw = "{\"type\":\"call\",\"tool\":\"alias_tool\"}";
        ProbeSuiteRunner.ProbeCase c1 = new ProbeSuiteRunner.ProbeCase(ConfigId.schema_B, specPut, 0, raw);
        ProbeSuiteRunner.ProbeCase c2 = new ProbeSuiteRunner.ProbeCase(ConfigId.schema_B, specDelete, 0, raw);

        ProbeSuiteRunner.ProbeReport report = suite.runSuite(
                123L,
                KeyValueWorld::new,
                specs,
                List.of(c1, c2)
        );

        assertEquals(2, report.totalCases());
        assertEquals(0, report.cacheHits());
        assertEquals(2, report.snapshots().size());
    }
}
