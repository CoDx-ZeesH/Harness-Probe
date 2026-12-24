package edu.hp.runtime;

import edu.hp.contracts.Ct1Enums.ConfigId;
import edu.hp.gen.EpisodeGenerator.EpisodeSpec;

@FunctionalInterface
public interface InferenceSource {
    String completeTurn(ConfigId configId, EpisodeSpec episode, String renderedSchemas);
}