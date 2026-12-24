package edu.hp.runtime;

import edu.hp.bench.ood.OodProbeSpec;
import edu.hp.cache.RolloutCache;
import edu.hp.client.PythonInferenceClient;
import edu.hp.contracts.Ct1Enums.ConfigId;
import edu.hp.gen.EpisodeGenerator;
import edu.hp.mech.SchemaRenderer;
import edu.hp.probe.ProbeSuiteRunner;
import edu.hp.rollout.EpisodeRunner;
import edu.hp.store.ProbeReportStore;
import edu.hp.worlds.KeyValueWorld;

import java.nio.file.Path;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

public final class HarnessProbeCli {

    private HarnessProbeCli() {}

    private record CliOptions(
            String runId,
            Path outputPath,
            boolean live,
            String baseUrl,
            String model,
            Duration timeout
    ) {}

    public static void main(String[] args) throws Exception {
        CliOptions opts = parseArgs(args);

        EpisodeGenerator generator = new EpisodeGenerator();
        RolloutCache cache = new RolloutCache(64);
        ProbeSuiteRunner suite = new ProbeSuiteRunner(
                generator,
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

        String liveOutput = "{\"type\":\"final\",\"content\":\"done\"}";
        if (opts.live()) {
            if (opts.baseUrl() == null || opts.baseUrl().isBlank()) {
                throw new IllegalArgumentException("--live requires --base-url <url>");
            }
            PythonInferenceClient client = new PythonInferenceClient(opts.baseUrl(), opts.timeout());
            InferenceSource source = new ClientInferenceSource(client, opts.model());
            EpisodeGenerator.EpisodeSpec probeEpisode = generator.generateKvEpisode(123L, 2);
            liveOutput = source.completeTurn(ConfigId.schema_B, probeEpisode, "put(key, value)");
        }

        List<ProbeSuiteRunner.ProbeCase> cases = List.of(
                new ProbeSuiteRunner.ProbeCase(ConfigId.schema_B, renameSpec, 0, "{\"type\":\"call\",\"tool\":\"set_kv\"}"),
                new ProbeSuiteRunner.ProbeCase(ConfigId.schema_B, renameSpec, 0, "{\"type\":\"call\",\"tool\":\"set_kv\"}"),
                new ProbeSuiteRunner.ProbeCase(ConfigId.schema_B, null, 1, "not-json"),
                new ProbeSuiteRunner.ProbeCase(ConfigId.schema_B, null, 2, liveOutput)
        );

        ProbeSuiteRunner.ProbeReport report = suite.runSuite(123L, KeyValueWorld::new, specs, cases);
        ProbeReportStore store = new ProbeReportStore();
        store.appendJsonLine(opts.outputPath(), opts.runId(), report);
        System.out.println(store.toJsonLine(opts.runId(), report));
    }

    private static CliOptions parseArgs(String[] args) {
        String runId = "local-probe-run";
        Path outputPath = Path.of("target", "probe-reports.jsonl");
        boolean live = false;
        String baseUrl = null;
        String model = "default";
        Duration timeout = Duration.ofSeconds(30);
        List<String> positional = new ArrayList<>();

        for (int i = 0; i < args.length; i++) {
            String arg = args[i];
            switch (arg) {
                case "--live" -> live = true;
                case "--base-url" -> baseUrl = requireValue(args, ++i, "--base-url");
                case "--model" -> model = requireValue(args, ++i, "--model");
                case "--timeout-sec" -> timeout = Duration.ofSeconds(Long.parseLong(requireValue(args, ++i, "--timeout-sec")));
                default -> {
                    if (arg.startsWith("--")) {
                        throw new IllegalArgumentException("Unknown option: " + arg);
                    }
                    positional.add(arg);
                }
            }
        }

        if (!positional.isEmpty()) { runId = positional.get(0); }
        if (positional.size() > 1) { outputPath = Path.of(positional.get(1)); }
        return new CliOptions(runId, outputPath, live, baseUrl, model, timeout);
    }

    private static String requireValue(String[] args, int idx, String flag) {
        if (idx < 0 || idx >= args.length) {
            throw new IllegalArgumentException("Missing value for " + flag);
        }
        return args[idx];
    }
}
