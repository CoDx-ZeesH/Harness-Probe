package edu.hp.gen;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;

class EpisodeGeneratorTest {

    @Test
    void generatesDeterministicEpisodes() {
        EpisodeGenerator gen = new EpisodeGenerator();

        EpisodeGenerator.EpisodeSpec first = gen.generateKvEpisode(100L, 1);
        EpisodeGenerator.EpisodeSpec repeat = gen.generateKvEpisode(100L, 1);

        assertEquals(first, repeat);
        assertEquals("kv_world_v1", first.worldId());
        assertFalse(first.allowedTools().isEmpty());
    }
}