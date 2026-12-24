package edu.hp.runtime;

import edu.hp.client.InferenceApiModels.InferenceRequest;
import edu.hp.client.InferenceApiModels.InferenceResponse;
import edu.hp.client.PythonInferenceClient;
import edu.hp.contracts.Ct1Enums.ConfigId;
import edu.hp.gen.EpisodeGenerator.EpisodeSpec;

import java.util.List;
import java.util.Map;
import java.util.Objects;

public final class ClientInferenceSource implements InferenceSource {

    private final PythonInferenceClient client;
    private final String modelId;

    public ClientInferenceSource(PythonInferenceClient client, String modelId) {
        this.client = Objects.requireNonNull(client, "client must not be null");
        this.modelId = Objects.requireNonNull(modelId, "modelId must not be null");
    }

    @Override
    public String completeTurn(ConfigId configId, EpisodeSpec episode, String renderedSchemas) {
        Objects.requireNonNull(configId, "configId must not be null");
        Objects.requireNonNull(episode, "episode must not be null");

        String prompt = "config=" + configId.name()
                + "\nepisode=" + episode.episodeId()
                + "\nworld=" + episode.worldId()
                + "\nschemas=" + Objects.toString(renderedSchemas, "");

        InferenceRequest request = new InferenceRequest(
                modelId,
                List.of(Map.of("role", "user", "content", prompt)),
                0.0,
                512
        );
        InferenceResponse response = client.generate(request);
        return response.text();
    }
}