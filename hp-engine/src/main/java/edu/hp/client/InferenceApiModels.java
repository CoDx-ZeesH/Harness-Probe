package edu.hp.client;

import java.util.List;
import java.util.Map;

public final class InferenceApiModels {

    private InferenceApiModels() {}

    public record InferenceRequest(String model, List<Map<String, String>> messages, double temperature, int maxTokens) {}

    public record InferenceResponse(String text) {}
}
