package edu.hp.contracts;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Objects;

public final class ContractHashes {

    private ContractHashes() {
    }

    public static String sha256Hex(String utf8Text) {
        Objects.requireNonNull(utf8Text, "utf8Text must not be null");
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            byte[] bytes = digest.digest(utf8Text.getBytes(StandardCharsets.UTF_8));
            StringBuilder hex = new StringBuilder(bytes.length * 2);
            for (byte b : bytes) {
                hex.append(String.format("%02x", b & 0xff));
            }
            return hex.toString();
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException("SHA-256 unavailable", e);
        }
    }

    public static String promptsCanonical(Map<String, ?> components) {
        Objects.requireNonNull(components, "components must not be null");
        Map<String, Object> wrapper = new LinkedHashMap<>();
        wrapper.put("components", components);
        return CanonicalJson.encode(wrapper);
    }

    public static String promptsSha256(Map<String, ?> components) {
        return sha256Hex(promptsCanonical(components));
    }

    public static String comparabilityKeyCanonical(Map<String, Object> input) {
        Objects.requireNonNull(input, "input must not be null");
        Map<String, Object> payload = new LinkedHashMap<>(input);
        payload.put("key_version", 1);
        return CanonicalJson.encode(payload);
    }

    public static String comparabilityKeySha256(Map<String, Object> input) {
        return sha256Hex(comparabilityKeyCanonical(input));
    }

    public static String episodeIdCanonical(
            String modelId,
            String sliceId,
            String split,
            String taskId,
            String configId,
            int replicateId
    ) {
        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("model_id", Identifiers.requireModelId(modelId));
        payload.put("slice_id", Ct1Enums.SliceId.valueOf(sliceId).name());
        payload.put("split", Ct1Enums.Split.valueOf(split).name());
        payload.put("task_id", Identifiers.requireTaskId(taskId));
        payload.put("config_id", Ct1Enums.ConfigId.valueOf(configId).name());
        payload.put("replicate_id", replicateId);
        return CanonicalJson.encode(payload);
    }

    public static String episodeIdSha256(
            String modelId,
            String sliceId,
            String split,
            String taskId,
            String configId,
            int replicateId
    ) {
        return sha256Hex(episodeIdCanonical(modelId, sliceId, split, taskId, configId, replicateId));
    }
}