package edu.hp.mech;

import edu.hp.contracts.ConfigValidationException;
import edu.hp.contracts.Ct1Enums.ConfigId;
import edu.hp.contracts.Ct1Enums.State;

import java.util.ArrayList;
import java.util.List;
import java.util.Objects;

public record MechanismConfig(
        ConfigId configId,
        State schemaState,
        State parserState,
        State decodingState
) {
    public static final String ERROR_CONFIG_ID_INVALID = "REC_CONFIG_ID_INVALID";

    private record ExpectedStates(State schema, State parser, State decoding) {}

    public MechanismConfig {
        Objects.requireNonNull(configId, "configId must not be null");
        Objects.requireNonNull(schemaState, "schemaState must not be null");
        Objects.requireNonNull(parserState, "parserState must not be null");
        Objects.requireNonNull(decodingState, "decodingState must not be null");

        ExpectedStates expected = expectedStates(configId);
        if (schemaState != expected.schema
                || parserState != expected.parser
                || decodingState != expected.decoding) {
            throw new ConfigValidationException(List.of(
                    new ConfigValidationException.ValidationError(
                            ERROR_CONFIG_ID_INVALID,
                            "config_id",
                            "tuple (" + schemaState + "," + parserState + "," + decodingState
                                    + ") does not match " + configId
                    )
            ));
        }
    }

    private static ExpectedStates expectedStates(ConfigId configId) {
        return switch (configId) {
            case H0 -> new ExpectedStates(State.A, State.A, State.A);
            case schema_B -> new ExpectedStates(State.B, State.A, State.A);
            case parser_B -> new ExpectedStates(State.A, State.B, State.A);
            case decoding_B -> new ExpectedStates(State.A, State.A, State.B);
            case inter_PB_DB -> new ExpectedStates(State.A, State.B, State.B);
        };
    }

    public static MechanismConfig fromConfigId(ConfigId configId) {
        Objects.requireNonNull(configId, "configId must not be null");
        ExpectedStates expected = expectedStates(configId);
        return new MechanismConfig(configId, expected.schema, expected.parser, expected.decoding);
    }

    public void validateForProbe() {
        if (configId == ConfigId.inter_PB_DB) {
            List<ConfigValidationException.ValidationError> errors = new ArrayList<>();
            errors.add(new ConfigValidationException.ValidationError(
                    ERROR_CONFIG_ID_INVALID,
                    "config_id",
                    "inter_PB_DB is not used by probes"
            ));
            throw new ConfigValidationException(errors);
        }
    }
}