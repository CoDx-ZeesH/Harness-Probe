package edu.hp.mech;

import edu.hp.contracts.Ct1Enums.State;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class OutputParserTest {

    @Test
    void parsesToolCallWithArgsAndScalars() {
        OutputParser parser = new OutputParser();
        String raw = "{\"type\":\"call\",\"tool\":\"put\",\"args\":{\"key\":\"k1\",\"value\":\"v1\",\"count\":3,\"flag\":true}}";
        OutputParser.ParsedOutput parsed = parser.parse(raw, State.A);
        assertEquals(OutputParser.Kind.TOOL_CALL, parsed.kind());
        assertEquals("put", parsed.toolName());
        assertEquals("k1", parsed.arguments().get("key"));
        assertEquals("v1", parsed.arguments().get("value"));
        assertEquals(3L, parsed.arguments().get("count"));
        assertEquals(Boolean.TRUE, parsed.arguments().get("flag"));
        assertFalse(parsed.repaired());
    }

    @Test
    void supportsArgumentsAliasAndStateBRepair() {
        OutputParser parser = new OutputParser();
        String raw = "```json\n{\"type\":\"call\",\"tool\":\"put\",\"arguments\":{\"key\":\"k2\",\"value\":\"v2\",}}\n```";
        OutputParser.ParsedOutput parsed = parser.parse(raw, State.B);
        assertEquals(OutputParser.Kind.TOOL_CALL, parsed.kind());
        assertEquals("k2", parsed.arguments().get("key"));
        assertEquals("v2", parsed.arguments().get("value"));
        assertTrue(parsed.repaired());
    }
}
