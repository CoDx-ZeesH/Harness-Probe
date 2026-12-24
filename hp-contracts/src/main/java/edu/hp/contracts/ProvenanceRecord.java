package edu.hp.contracts;

import java.util.ArrayList;
import java.util.List;
import java.util.regex.Pattern;

public record ProvenanceRecord(
        String runId,
        String expId,
        String contractVersion,
        String gitCommit,
        String machineId,
        String hardwareProfile,
        String runtimeProfile,
        String llamaCppBuild,
        String serverFingerprint,
        String modelId,
        String modelSha256,
        String promptsSha256,
        String comparabilityKey,
        Ct1Enums.ExecutionMode executionMode,
        String createdAt
) {
    public static final String ERROR_PROVENANCE_MISSING = "REC_PROVENANCE_MISSING";
    public static final String ERROR_MOCK_IN_COLLECTION = "REC_MOCK_IN_COLLECTION";
    public static final String ERROR_PROFILE_NOT_COLLECTABLE = "REC_PROFILE_NOT_COLLECTABLE";

    private static final Pattern GIT_COMMIT_HEX = Pattern.compile("^[0-9a-f]{40}$");
    private static final Pattern SHA256_HEX = Pattern.compile("^[0-9a-f]{64}$");
    private static final Pattern CREATED_AT_UTC_MS = Pattern.compile("^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}\\.\\d{3}Z$");

    public ProvenanceRecord {
        List<ConfigValidationException.ValidationError> errors = new ArrayList<>();

        requireNonBlank(errors, "run_id", runId);
        requireNonBlank(errors, "exp_id", expId);
        requireNonBlank(errors, "contract_version", contractVersion);
        requireNonBlank(errors, "git_commit", gitCommit);
        requireNonBlank(errors, "machine_id", machineId);
        requireNonBlank(errors, "hardware_profile", hardwareProfile);
        requireNonBlank(errors, "runtime_profile", runtimeProfile);
        requireNonBlank(errors, "llama_cpp_build", llamaCppBuild);
        requireNonBlank(errors, "server_fingerprint", serverFingerprint);
        requireNonBlank(errors, "model_id", modelId);
        requireNonBlank(errors, "model_sha256", modelSha256);
        requireNonBlank(errors, "prompts_sha256", promptsSha256);
        requireNonBlank(errors, "comparability_key", comparabilityKey);
        if (executionMode == null) {
            errors.add(new ConfigValidationException.ValidationError(
                    ERROR_PROVENANCE_MISSING, "execution_mode", "must not be null"
            ));
        }
        requireNonBlank(errors, "created_at", createdAt);

        if (gitCommit != null && !GIT_COMMIT_HEX.matcher(gitCommit).matches()) {
            errors.add(new ConfigValidationException.ValidationError(
                    "CFG_SCHEMA_INVALID", "git_commit", "must be 40-char lowercase hex"
            ));
        }
        if (modelSha256 != null && !SHA256_HEX.matcher(modelSha256).matches()) {
            errors.add(new ConfigValidationException.ValidationError(
                    "CFG_SCHEMA_INVALID", "model_sha256", "must be 64-char lowercase hex"
            ));
        }
        if (promptsSha256 != null && !SHA256_HEX.matcher(promptsSha256).matches()) {
            errors.add(new ConfigValidationException.ValidationError(
                    "CFG_SCHEMA_INVALID", "prompts_sha256", "must be 64-char lowercase hex"
            ));
        }
        if (comparabilityKey != null && !SHA256_HEX.matcher(comparabilityKey).matches()) {
            errors.add(new ConfigValidationException.ValidationError(
                    "CFG_SCHEMA_INVALID", "comparability_key", "must be 64-char lowercase hex"
            ));
        }
        if (createdAt != null && !CREATED_AT_UTC_MS.matcher(createdAt).matches()) {
            errors.add(new ConfigValidationException.ValidationError(
                    "CFG_SCHEMA_INVALID", "created_at", "must be ISO-8601 UTC with Z and ms"
            ));
        }

        if (!errors.isEmpty()) {
            throw new ConfigValidationException(errors);
        }
    }

    public void validateForCollection(boolean runtimeProfileCollectionAllowed) {
        List<ConfigValidationException.ValidationError> errors = new ArrayList<>();
        if (executionMode == Ct1Enums.ExecutionMode.mock) {
            errors.add(new ConfigValidationException.ValidationError(
                    ERROR_MOCK_IN_COLLECTION, "execution_mode", "mock records are forbidden in collection"
            ));
        }
        if (!runtimeProfileCollectionAllowed) {
            errors.add(new ConfigValidationException.ValidationError(
                    ERROR_PROFILE_NOT_COLLECTABLE, "runtime_profile", "collection_allowed is false"
            ));
        }
        if (!errors.isEmpty()) {
            throw new ConfigValidationException(errors);
        }
    }

    private static void requireNonBlank(
            List<ConfigValidationException.ValidationError> errors,
            String field,
            String value
    ) {
        if (value == null || value.isBlank()) {
            errors.add(new ConfigValidationException.ValidationError(
                    ERROR_PROVENANCE_MISSING, field, "must not be null or blank"
            ));
        }
    }
}