package edu.hp.runtime;

import edu.hp.bench.ood.OodProbeSpec;
import edu.hp.cache.RolloutCache;
import edu.hp.contracts.Ct1Enums.ConfigId;
import edu.hp.gen.EpisodeGenerator;
import edu.hp.mech.SchemaRenderer;
import edu.hp.probe.ProbeSuiteRunner;
import edu.hp.rollout.EpisodeRunner;
import edu.hp.store.ProbeReportStore;
import edu.hp.worlds.KeyValueWorld;

import java.nio.file.Path;
import java.util.List;
import java.util.Map;

public final class HarnessProbeCli {

    private HarnessProbeCli() {}

    public static void main(String[] args) throws Exception {
        String runId = args.length > 0 ? args[0] : "local-probe-run";
        Path outputPath = args.length > 1 ? Path.of(args[1]) : Path.of("target", "probe-reports.jsonl");

        RolloutCache cache = new RolloutCache(64);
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
                new SchemaRenderer.ToolSpec("put", "Stores a key/value pair", List.of(
                        new SchemaRenderer.ParamSpec("key", "string", true, List.of()),
                        new SchemaRenderer.ParamSpec("value", "string", true, List.of())
                ))
        );

        List<ProbeSuiteRunner.ProbeCase> cases = List.of(
                new ProbeSuiteRunner.ProbeCase(ConfigId.schema_B, renameSpec, 0, "{\"type\":\"call\",\"tool\":\"set_kv\"}"),
                new ProbeSuiteRunner.ProbeCase(ConfigId.schema_B, renameSpec, 0, "{\"type\":\"call\",\"tool\":\"set_kv\"}"),
                new ProbeSuiteRunner.ProbeCase(ConfigId.schema_B, null, 1, "not-json"),
                new ProbeSuiteRunner.ProbeCase(ConfigId.schema_B, null, 2, "{\"type\":\"final\",\"content\":\"done\"}")
        );

        ProbeSuiteRunner.ProbeReport report = suite.runSuite(123L, KeyValueWorld::new, specs, cases);
        ProbeReportStore store = new ProbeReportStore();
        store.appendJsonLine(outputPath, runId, report);
        System.out.println(store.toJsonLine(runId, report));
    }
}