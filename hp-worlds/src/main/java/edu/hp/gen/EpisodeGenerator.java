package edu.hp.gen;

import java.util.List;
import java.util.Objects;
import java.util.SplittableRandom;

public final class EpisodeGenerator {

    public static final List<String> KV_TOOLS = List.of("get", "put", "delete", "keys");

    public record EpisodeSpec(
            String episodeId,
            long seed,
            String worldId,
            List<String> allowedTools,
            String targetKey,
            String targetValue
    ) {
        public EpisodeSpec {
            Objects.requireNonNull(episodeId, "episodeId must not be null");
            Objects.requireNonNull(worldId, "worldId must not be null");
            allowedTools = List.copyOf(allowedTools);
            Objects.requireNonNull(targetKey, "targetKey must not be null");
            Objects.requireNonNull(targetValue, "targetValue must not be null");
        }
    }

    public EpisodeSpec generateKvEpisode(long baseSeed, int index) {
        SplittableRandom rng = new SplittableRandom(baseSeed ^ (index * 0x9E3779B97F4A7C15L));
        long episodeSeed = rng.nextLong();
        int keySuffix = rng.nextInt(1000, 9999);
        int valSuffix = rng.nextInt(100, 999);
        String episodeId = "kv-ep-" + index;
        String targetKey = "cfg_" + keySuffix;
        String targetValue = "val_" + valSuffix;
        return new EpisodeSpec(episodeId, episodeSeed, "kv_world_v1", KV_TOOLS, targetKey, targetValue);
    }
}