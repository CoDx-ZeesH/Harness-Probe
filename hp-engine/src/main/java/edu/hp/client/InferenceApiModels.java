package edu.hp.client;

import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.UUID;

public final class InferenceApiModels {

    private InferenceApiModels() {}

    public record Message(String role, String content) {}

    public record Sampling(
            double temperature,
            double topP,
            int topK,
            long seed,
            int maxTokens
    ) {
        public Sampling {
            if (maxTokens < 1) {
                throw new IllegalArgumentException("maxTokens must be >= 1");
            }
        }
    }

    public sealed interface Constraint permits NoConstraint, JsonSchemaConstraint, GbnfConstraint {
        String kind();
    }

    public record NoConstraint() implements Constraint {
        @Override
        public String kind() {
            return "none";
        }
    }

    public record JsonSchemaConstraint(String jsonSchemaJson) implements Constraint {
        public JsonSchemaConstraint {
            Objects.requireNonNull(jsonSchemaJson, "jsonSchemaJson must not be null");
        }

        @Override
        public String kind() {
            return "json_schema";
        }
    }

    public record GbnfConstraint(String gbnf) implements Constraint {
        public GbnfConstraint {
            if (gbnf == null || gbnf.isBlank()) {
                throw new IllegalArgumentException("gbnf must not be blank");
            }
        }

        @Override
        public String kind() {
            return "gbnf";
        }
    }

    public record GenerateRequest(
            String requestId,
            String modelId,
            List<Message> messages,
            Constraint constraint,
            Sampling sampling,
            Double timeoutS
    ) {
        public GenerateRequest {
            if (requestId == null || requestId.isBlank()) {
                requestId = UUID.randomUUID().toString();
            }
            Objects.requireNonNull(modelId, "modelId must not be null");
            Objects.requireNonNull(messages, "messages must not be null");
            if (messages.isEmpty()) {
                throw new IllegalArgumentException("messages must not be empty");
            }
            constraint = (constraint == null) ? new NoConstraint() : constraint;
            Objects.requireNonNull(sampling, "sampling must not be null");
        }
    }

    public record GenerateResponse(
            String text,
            String finishReason,
            Integer promptTokens,
            Integer completionTokens,
            Map<String, Object> timings,
            String serverFingerprint
    ) {
        public GenerateResponse(
                String text,
                String finishReason,
                Integer promptTokens,
                Integer completionTokens,
                String serverFingerprint
        ) {
            this(text, finishReason, promptTokens, completionTokens, Map.of(), serverFingerprint);
        }
    }

    public record InferenceRequest(
            String model,
            List<Map<String, String>> messages,
            double temperature,
            int maxTokens
    ) {
        public GenerateRequest toGenerateRequest(String requestId, Sampling defaults) {
            List<Message> mapped = messages.stream()
                    .map(m -> new Message(
                            Objects.toString(m.get("role"), "user"),
                            Objects.toString(m.get("content"), "")
                    ))
                    .toList();
            Sampling sampling = new Sampling(
                    temperature,
                    defaults.topP(),
                    defaults.topK(),
                    defaults.seed(),
                    Math.max(1, maxTokens)
            );
            return new GenerateRequest(requestId, model, mapped, new NoConstraint(), sampling, null);
        }
    }

    public record InferenceResponse(String text) {
        public static InferenceResponse from(GenerateResponse resp) {
            return new InferenceResponse(resp.text());
        }
    }
}
