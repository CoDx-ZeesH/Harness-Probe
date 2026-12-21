package edu.hp.contracts;

import org.junit.jupiter.api.Test;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

class GoldenVectorsTest {

    private static final Path FIXTURE_PATH = Path.of("..", "contracts", "fixtures", "ct1", "golden_vectors.json");

    @Test
    void verifiesCanonicalJsonAndHashesAgainstGoldenVectors() {
        Path resolved = FIXTURE_PATH.toFile().exists()
                ? FIXTURE_PATH
                : Path.of("contracts", "fixtures", "ct1", "golden_vectors.json");
        ObjectMapper mapper = new ObjectMapper();
        JsonNode root = mapper.readTree(resolved.toFile());

        for (JsonNode vec : root.get("canonical_json")) {
            String id = vec.get("id").asString();
            String expectedCanonical = vec.get("canonical").asString();
            String expectedSha = vec.get("sha256").asString();

            Object input = toJavaValue(vec.get("input"));
            String actualCanonical = CanonicalJson.encode(input);
            assertEquals(expectedCanonical, actualCanonical, "canonical mismatch for " + id);
            assertEquals(expectedSha, ContractHashes.sha256Hex(actualCanonical), "sha256 mismatch for " + id);
        }

        for (JsonNode vec : root.get("prompts_sha256")) {
            String id = vec.get("id").asString();
            Map<String, String> input = toStringMap(vec.get("input"));
            assertEquals(vec.get("canonical").asString(), ContractHashes.promptsCanonical(input), "prompts canonical " + id);
            assertEquals(vec.get("sha256").asString(), ContractHashes.promptsSha256(input), "prompts sha256 " + id);
        }

        for (JsonNode vec : root.get("comparability_key")) {
            String id = vec.get("id").asString();
            Map<String, Object> input = toObjectMap(vec.get("input"));
            assertEquals(vec.get("canonical").asString(), ContractHashes.comparabilityKeyCanonical(input), "comp canonical " + id);
            assertEquals(vec.get("sha256").asString(), ContractHashes.comparabilityKeySha256(input), "comp sha256 " + id);
        }

        for (JsonNode vec : root.get("episode_id")) {
            JsonNode input = vec.get("input");
            String actualCanonical = ContractHashes.episodeIdCanonical(
                    input.get("model_id").asString(),
                    input.get("slice_id").asString(),
                    input.get("split").asString(),
                    input.get("task_id").asString(),
                    input.get("config_id").asString(),
                    input.get("replicate_id").asInt()
            );
            assertEquals(vec.get("canonical").asString(), actualCanonical);
            assertEquals(vec.get("sha256").asString(), ContractHashes.sha256Hex(actualCanonical));
        }

        for (JsonNode vec : root.get("canonical_decimal_rejected")) {
            double input = vec.get("input").asDouble();
            assertThrows(IllegalArgumentException.class, () -> CanonicalJson.formatDecimal6(input));
        }

        JsonNode ids = root.get("identifiers");
        assertValidInvalid(ids.get("exp_id"), Identifiers::requireExpId);
        assertValidInvalid(ids.get("run_id"), Identifiers::requireRunId);
        assertValidInvalid(ids.get("analysis_id"), Identifiers::requireAnalysisId);
        assertValidInvalid(ids.get("task_id"), Identifiers::requireTaskId);
        assertValidInvalid(ids.get("prefix_id"), Identifiers::requirePrefixId);
        assertValidInvalid(ids.get("model_id"), Identifiers::requireModelId);
        assertValidInvalid(ids.get("unit_id"), Identifiers::requireUnitId);
        assertValidInvalid(ids.get("episode_id"), Identifiers::requireEpisodeId);
    }

    private static Object toJavaValue(JsonNode node) {
        if (node == null || node.isNull()) {
            return null;
        }
        if (node.isBoolean()) {
            return node.asBoolean();
        }
        if (node.isIntegralNumber()) {
            return node.asLong();
        }
        if (node.isFloatingPointNumber()) {
            return node.decimalValue();
        }
        if (node.isString()) {
            return node.asString();
        }
        if (node.isArray()) {
            List<Object> list = new ArrayList<>(node.size());
            for (JsonNode item : node) {
                list.add(toJavaValue(item));
            }
            return list;
        }
        if (node.isObject()) {
            return toObjectMap(node);
        }
        throw new IllegalArgumentException("Unsupported JsonNode: " + node.getNodeType());
    }

    private static Map<String, Object> toObjectMap(JsonNode node) {
        Map<String, Object> map = new LinkedHashMap<>();
        for (Map.Entry<String, JsonNode> entry : node.properties()) {
            map.put(entry.getKey(), toJavaValue(entry.getValue()));
        }
        return map;
    }

    private static Map<String, String> toStringMap(JsonNode node) {
        Map<String, String> map = new LinkedHashMap<>();
        for (Map.Entry<String, JsonNode> entry : node.properties()) {
            map.put(entry.getKey(), entry.getValue().asString());
        }
        return map;
    }

    @FunctionalInterface
    private interface Validator {
        String validate(String value);
    }

    private static void assertValidInvalid(JsonNode section, Validator validator) {
        for (JsonNode valid : section.get("valid")) {
            String value = valid.asString();
            assertEquals(value, validator.validate(value));
        }
        for (JsonNode invalid : section.get("invalid")) {
            String value = invalid.asString();
            Identifiers.InvalidIdentifierException ex = assertThrows(
                    Identifiers.InvalidIdentifierException.class,
                    () -> validator.validate(value),
                    "expected invalid: " + value
            );
            assertEquals(Identifiers.ERROR_CODE_INVALID_ID, ex.code());
        }
    }
}