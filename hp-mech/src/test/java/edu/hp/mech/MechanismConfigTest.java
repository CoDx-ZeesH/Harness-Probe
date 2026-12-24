package edu.hp.mech;

import edu.hp.contracts.ConfigValidationException;
import edu.hp.contracts.Ct1Enums.ConfigId;
import edu.hp.contracts.Ct1Enums.State;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

class MechanismConfigTest {

    @Test
    void mapsAllFiveConfigIdsToExpectedTuples() {
        assertEquals(new MechanismConfig(ConfigId.H0, State.A, State.A, State.A), MechanismConfig.fromConfigId(ConfigId.H0));
        assertEquals(new MechanismConfig(ConfigId.schema_B, State.B, State.A, State.A), MechanismConfig.fromConfigId(ConfigId.schema_B));
        assertEquals(new MechanismConfig(ConfigId.parser_B, State.A, State.B, State.A), MechanismConfig.fromConfigId(ConfigId.parser_B));
        assertEquals(new MechanismConfig(ConfigId.decoding_B, State.A, State.A, State.B), MechanismConfig.fromConfigId(ConfigId.decoding_B));
        assertEquals(new MechanismConfig(ConfigId.inter_PB_DB, State.A, State.B, State.B), MechanismConfig.fromConfigId(ConfigId.inter_PB_DB));
    }

    @Test
    void rejectsTupleMismatchAndProbeInteractionTuple() {
        ConfigValidationException mismatch = assertThrows(
                ConfigValidationException.class,
                () -> new MechanismConfig(ConfigId.H0, State.B, State.A, State.A)
        );
        assertEquals(MechanismConfig.ERROR_CONFIG_ID_INVALID, mismatch.errors().getFirst().code());

        MechanismConfig inter = MechanismConfig.fromConfigId(ConfigId.inter_PB_DB);
        ConfigValidationException probeErr = assertThrows(ConfigValidationException.class, inter::validateForProbe);
        assertEquals(MechanismConfig.ERROR_CONFIG_ID_INVALID, probeErr.errors().getFirst().code());
    }
}