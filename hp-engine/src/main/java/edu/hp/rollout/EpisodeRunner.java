package edu.hp.rollout;

import edu.hp.gen.EpisodeGenerator.EpisodeSpec;
import edu.hp.mech.GrammarCompiler;
import edu.hp.mech.MechanismConfig;
import edu.hp.mech.OutputParser;
import edu.hp.mech.SchemaRenderer;
import edu.hp.worlds.SandboxWorld;

import java.util.List;
import java.util.Map;
import java.util.Objects;

public final class EpisodeRunner {

    public record RunResult(
            String episodeId,
            String worldId,
            String renderedSchemas,
            GrammarCompiler.ConstraintSpec grammarConstraint,
            boolean completed,
            String finalAnswer,
            String finalSnapshot
    ) {}

    private final SchemaRenderer schemaRenderer = new SchemaRenderer();
    private final OutputParser outputParser = new OutputParser();
    private final GrammarCompiler grammarCompiler = new GrammarCompiler();

    public RunResult runSingleTurn(
            MechanismConfig config,
            EpisodeSpec episode,
            SandboxWorld world,
            List<SchemaRenderer.ToolSpec> toolSpecs,
            String modelRawOutput
    ) {
        return runSingleTurn(config, episode, world, toolSpecs, modelRawOutput, false);
    }

    public RunResult runSingleTurn(
            MechanismConfig config,
            EpisodeSpec episode,
            SandboxWorld world,
            List<SchemaRenderer.ToolSpec> toolSpecs,
            String modelRawOutput,
            boolean allowArgumentFallback
    ) {
        Objects.requireNonNull(config, "config must not be null");
        Objects.requireNonNull(episode, "episode must not be null");
        Objects.requireNonNull(world, "world must not be null");
        Objects.requireNonNull(toolSpecs, "toolSpecs must not be null");
        Objects.requireNonNull(modelRawOutput, "modelRawOutput must not be null");

        world.reset(episode.seed());

        String renderedSchemas = toolSpecs.stream()
                .map(spec -> schemaRenderer.render(spec, config.schemaState()))
                .reduce((a, b) -> a + "\n\n" + b)
                .orElse("");

        GrammarCompiler.ConstraintSpec constraint = grammarCompiler.compile(
                episode.allowedTools(),
                config.decodingState()
        );

        OutputParser.ParsedOutput parsed = outputParser.parse(modelRawOutput, config.parserState());

        if (parsed.kind() == OutputParser.Kind.TOOL_CALL) {
            Map<String, Object> args = (parsed.arguments().isEmpty() && allowArgumentFallback)
                    ? Map.of("key", episode.targetKey(), "value", episode.targetValue())
                    : parsed.arguments();
            world.execute(parsed.toolName(), args);
            return new RunResult(
                    episode.episodeId(),
                    world.worldId(),
                    renderedSchemas,
                    constraint,
                    false,
                    null,
                    world.stateSnapshot()
            );
        }

        return new RunResult(
                episode.episodeId(),
                world.worldId(),
                renderedSchemas,
                constraint,
                true,
                parsed.finalText(),
                world.stateSnapshot()
        );
    }
}
