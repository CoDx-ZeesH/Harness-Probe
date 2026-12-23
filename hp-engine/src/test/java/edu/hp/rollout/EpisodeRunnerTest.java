package edu.hp.rollout;

import edu.hp.contracts.Ct1Enums.ConfigId;
import edu.hp.gen.EpisodeGenerator;
import edu.hp.mech.MechanismConfig;
import edu.hp.mech.SchemaRenderer;
import edu.hp.worlds.KeyValueWorld;
import org.junit.jupiter.api.Test;

import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class EpisodeRunnerTest {

    @Test
    void executesToolCallAndUpdatesWorldSnapshot() {
        EpisodeGenerator generator = new EpisodeGenerator();
        EpisodeGenerator.EpisodeSpec episode = generator.generateKvEpisode(77L, 0);
        MechanismConfig config = MechanismConfig.fromConfigId(ConfigId.schema_B);
        KeyValueWorld world = new KeyValueWorld();
        EpisodeRunner runner = new EpisodeRunner();

        List<SchemaRenderer.ToolSpec> specs = List.of(
                new SchemaRenderer.ToolSpec("put", "Stores a key/value pair", List.of(
                        new SchemaRenderer.ParamSpec("key", "string", true, List.of()),
                        new SchemaRenderer.ParamSpec("value", "string", true, List.of())
                ))
        );

        EpisodeRunner.RunResult result = runner.runSingleTurn(
                config,
                episode,
                world,
                specs,
                "{\"type\":\"call\",\"tool\":\"put\"}",
                true
        );

        assertFalse(result.completed());
        assertTrue(result.renderedSchemas().startsWith("put("));
        assertEquals("none", result.grammarConstraint().grammarKind());
        assertTrue(result.finalSnapshot().contains(episode.targetKey() + "=" + episode.targetValue()));
    }

    @Test
    void strictModeDoesNotSynthesizeMissingArguments() {
        EpisodeGenerator generator = new EpisodeGenerator();
        EpisodeGenerator.EpisodeSpec episode = generator.generateKvEpisode(77L, 0);
        MechanismConfig config = MechanismConfig.fromConfigId(ConfigId.schema_B);
        KeyValueWorld world = new KeyValueWorld();
        EpisodeRunner runner = new EpisodeRunner();

        List<SchemaRenderer.ToolSpec> specs = List.of(
                new SchemaRenderer.ToolSpec("put", "Stores a key/value pair", List.of(
                        new SchemaRenderer.ParamSpec("key", "string", true, List.of()),
                        new SchemaRenderer.ParamSpec("value", "string", true, List.of())
                ))
        );

        EpisodeRunner.RunResult result = runner.runSingleTurn(
                config,
                episode,
                world,
                specs,
                "{\"type\":\"call\",\"tool\":\"put\"}"
        );

        assertFalse(result.completed());
        assertFalse(result.finalSnapshot().contains(episode.targetKey() + "=" + episode.targetValue()));
    }

    @Test
    void executesExplicitToolCallInStrictModeWithoutFallback() {
        EpisodeGenerator generator = new EpisodeGenerator();
        EpisodeGenerator.EpisodeSpec episode = generator.generateKvEpisode(77L, 0);
        MechanismConfig config = MechanismConfig.fromConfigId(ConfigId.schema_B);
        KeyValueWorld world = new KeyValueWorld();
        EpisodeRunner runner = new EpisodeRunner();

        List<SchemaRenderer.ToolSpec> specs = List.of(
                new SchemaRenderer.ToolSpec("put", "Stores a key/value pair", List.of(
                        new SchemaRenderer.ParamSpec("key", "string", true, List.of()),
                        new SchemaRenderer.ParamSpec("value", "string", true, List.of())
                ))
        );

        String callJson = "{\"type\":\"call\",\"tool\":\"put\",\"args\":{\"key\":\"custom_k\",\"value\":\"custom_v\"}}";
        EpisodeRunner.RunResult result = runner.runSingleTurn(config, episode, world, specs, callJson);

        assertFalse(result.completed());
        assertTrue(result.finalSnapshot().contains("custom_k=custom_v;"));
        assertFalse(result.finalSnapshot().contains(episode.targetKey() + "=" + episode.targetValue()));
    }
}
