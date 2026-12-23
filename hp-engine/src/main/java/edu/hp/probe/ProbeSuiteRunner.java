package edu.hp.probe;

import edu.hp.bench.ood.OodProbeSpec;
import edu.hp.cache.RolloutCache;
import edu.hp.contracts.Ct1Enums.ConfigId;
import edu.hp.gen.EpisodeGenerator;
import edu.hp.mech.MechanismConfig;
import edu.hp.mech.OutputParser;
import edu.hp.mech.SchemaRenderer;
import edu.hp.rollout.EpisodeRunner;
import edu.hp.worlds.SandboxWorld;

import java.util.ArrayList;
import java.util.List;
import java.util.Objects;
import java.util.function.Supplier;

public final class ProbeSuiteRunner {

    public record ProbeCase(
            ConfigId configId,
            OodProbeSpec oodSpec,
            int episodeIndex,
            String rawOutput
    ) {}

    public record ProbeReport(
            int totalCases,
            int parsedOk,
            int parseErrors,
            int toolCalls,
            int finalAnswers,
            int cacheHits,
            List<String> snapshots
    ) {}

    private final EpisodeGenerator generator;
    private final OutputParser parser;
    private final EpisodeRunner runner;
    private final RolloutCache cache;

    public ProbeSuiteRunner(EpisodeGenerator generator, EpisodeRunner runner, RolloutCache cache) {
        this.generator = Objects.requireNonNull(generator, "generator must not be null");
        this.parser = new OutputParser();
        this.runner = Objects.requireNonNull(runner, "runner must not be null");
        this.cache = Objects.requireNonNull(cache, "cache must not be null");
    }

    public ProbeReport runSuite(
            long baseSeed,
            Supplier<SandboxWorld> worldFactory,
            List<SchemaRenderer.ToolSpec> toolSpecs,
            List<ProbeCase> cases
    ) {
        Objects.requireNonNull(worldFactory, "worldFactory must not be null");
        Objects.requireNonNull(toolSpecs, "toolSpecs must not be null");
        Objects.requireNonNull(cases, "cases must not be null");

        int parsedOk = 0;
        int parseErrors = 0;
        int toolCalls = 0;
        int finalAnswers = 0;
        int cacheHits = 0;
        List<String> snapshots = new ArrayList<>(cases.size());

        for (ProbeCase c : cases) {
            MechanismConfig config = MechanismConfig.fromConfigId(c.configId());
            EpisodeGenerator.EpisodeSpec episode = generator.generateKvEpisode(baseSeed, c.episodeIndex());
            String probeSignature = probeSignature(c.oodSpec());
            String normalizedOutput = applyAliasIfCall(c.rawOutput(), c.oodSpec(), config);
            String key = RolloutCache.cacheKey(
                    c.configId().name(),
                    probeSignature,
                    episode.episodeId(),
                    normalizedOutput
            );

            if (cache.get(key).isPresent()) {
                cacheHits++;
            }

            SandboxWorld world = worldFactory.get();

            try {
                EpisodeRunner.RunResult res = runner.runSingleTurn(
                        config,
                        episode,
                        world,
                        toolSpecs,
                        normalizedOutput
                );
                parsedOk++;
                if (res.completed()) {
                    finalAnswers++;
                } else {
                    toolCalls++;
                }
                snapshots.add(res.finalSnapshot());
                cache.put(key, res.finalSnapshot());
            } catch (OutputParser.ParseException ex) {
                parseErrors++;
                snapshots.add("PARSE_ERROR:" + ex.getMessage());
                cache.put(key, "PARSE_ERROR");
            }
        }

        return new ProbeReport(
                cases.size(),
                parsedOk,
                parseErrors,
                toolCalls,
                finalAnswers,
                cacheHits,
                List.copyOf(snapshots)
        );
    }

    private static String probeSignature(OodProbeSpec spec) {
        if (spec == null) {
            return "id";
        }
        return spec.probeId();
    }

    private String applyAliasIfCall(String rawOutput, OodProbeSpec oodSpec, MechanismConfig config) {
        if (oodSpec == null || rawOutput == null) {
            return rawOutput;
        }
        try {
            OutputParser.ParsedOutput parsed = parser.parse(rawOutput, config.parserState());
            if (parsed.kind() == OutputParser.Kind.TOOL_CALL) {
                String resolved = oodSpec.resolveTool(parsed.toolName());
                if (!resolved.equals(parsed.toolName())) {
                    String quotedOld = "\"tool\"\\s*:\\s*\"" + java.util.regex.Pattern.quote(parsed.toolName()) + "\"";
                    String replaced = rawOutput.replaceFirst(quotedOld, "\"tool\":\"" + resolved + "\"");
                    if (!replaced.equals(rawOutput)) {
                        return replaced;
                    }
                    return "{\"type\":\"call\",\"tool\":\"" + resolved + "\"}";
                }
            }
        } catch (OutputParser.ParseException ignored) {
            // Let the runner record the parse error consistently.
        }
        return rawOutput;
    }
}
