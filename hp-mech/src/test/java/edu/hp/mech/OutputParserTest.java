package edu.hp.mech;

import edu.hp.contracts.Ct1Enums.State;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class OutputParserTest {

    @Test
    void parsesStrictAndRepairedOutputs() {
        OutputParser parser = new OutputParser();

        OutputParser.ParsedOutput strictFinal = parser.parse(
                "{\"type\":\"final\",\"content\":\"done\"}",
                State.A
        );
        assertEquals(OutputParser.Kind.FINAL_ANSWER, strictFinal.kind());
        assertEquals("done", strictFinal.finalText());
        assertFalse(strictFinal.repaired());

        assertThrows(
                OutputParser.ParseException.class,
                () -> parser.parse("```json\n{\"type\":\"final\",\"content\":\"done\"}\n```", State.A)
        );

        OutputParser.ParsedOutput repairedCall = parser.parse(
                "```json\n{\"type\":\"call\",\"tool\":\"read_file\",}\n```",
                State.B
        );
        assertEquals(OutputParser.Kind.TOOL_CALL, repairedCall.kind());
        assertEquals("read_file", repairedCall.toolName());
        assertTrue(repairedCall.repaired());
    }
}