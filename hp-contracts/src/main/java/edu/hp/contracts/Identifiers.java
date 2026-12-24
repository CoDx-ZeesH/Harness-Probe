package edu.hp.contracts;

import java.util.Objects;
import java.util.regex.Pattern;

public final class Identifiers {

    public static final String ERROR_CODE_INVALID_ID = "REC_ID_INVALID";

    private static final Pattern EXP_ID = Pattern.compile("^EXP-[0-9]$");
    private static final Pattern RUN_ID = Pattern.compile("^run-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}$");
    private static final Pattern ANALYSIS_ID = Pattern.compile("^an-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}$");
    private static final Pattern TASK_ID = Pattern.compile(
            "^(w1_files|w2_calendar|w3_inventory|w4_ledger|ood_hospital|ood_smarthome|smoke_toy|bfcl_mt)-(calib|probe|eval|s4)-[0-9]{3}$"
    );
    private static final Pattern PREFIX_ID = Pattern.compile(
            "^(w1_files|w2_calendar|w3_inventory|w4_ledger|ood_hospital|ood_smarthome|smoke_toy|bfcl_mt)-(calib|probe|eval|s4)-[0-9]{3}-p[0-9]{2}$"
    );
    private static final Pattern MODEL_ID = Pattern.compile("^[a-z0-9_-]{1,64}$");
    private static final Pattern UNIT_ID = Pattern.compile(
            "^[a-z0-9_-]{1,64}-(w1_files|w2_calendar|w3_inventory|w4_ledger|ood_hospital|ood_smarthome|smoke_toy|bfcl_mt)-(schema|parser|decoding)$"
    );
    private static final Pattern EPISODE_ID = Pattern.compile("^[0-9a-f]{64}$");

    private Identifiers() {
    }

    public static final class InvalidIdentifierException extends IllegalArgumentException {
        private final String code;

        public InvalidIdentifierException(String code, String message) {
            super(code + ": " + message);
            this.code = code;
        }

        public String code() {
            return code;
        }
    }

    public static String requireExpId(String value) {
        return requireMatch(value, EXP_ID, "exp_id");
    }

    public static String requireRunId(String value) {
        return requireMatch(value, RUN_ID, "run_id");
    }

    public static String requireAnalysisId(String value) {
        return requireMatch(value, ANALYSIS_ID, "analysis_id");
    }

    public static String requireTaskId(String value) {
        return requireMatch(value, TASK_ID, "task_id");
    }

    public static String requirePrefixId(String value) {
        return requireMatch(value, PREFIX_ID, "prefix_id");
    }

    public static String requireModelId(String value) {
        return requireMatch(value, MODEL_ID, "model_id");
    }

    public static String requireUnitId(String value) {
        return requireMatch(value, UNIT_ID, "unit_id");
    }

    public static String requireEpisodeId(String value) {
        return requireMatch(value, EPISODE_ID, "episode_id");
    }

    private static String requireMatch(String value, Pattern pattern, String field) {
        Objects.requireNonNull(value, () -> ERROR_CODE_INVALID_ID + ": " + field + " must not be null");
        if (!pattern.matcher(value).matches()) {
            throw new InvalidIdentifierException(ERROR_CODE_INVALID_ID, "invalid " + field + ": '" + value + "'");
        }
        return value;
    }
}