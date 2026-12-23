package edu.hp.bench.ood;

import edu.hp.contracts.Ct1Enums.ConfigId;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;

class OodProbeSpecTest {

    @Test
    void resolvesAliasesAndFallsBackToOriginalName() {
        OodProbeSpec spec = new OodProbeSpec(
                "ood-rename-1",
                "tool_rename",
                ConfigId.schema_B,
                List.of("fetch_kv", "set_kv"),
                Map.of("fetch_kv", "get", "set_kv", "put")
        );

        assertEquals("get", spec.resolveTool("fetch_kv"));
        assertEquals("put", spec.resolveTool("set_kv"));
        assertEquals("keys", spec.resolveTool("keys"));
        assertNull(spec.resolveTool(null));
    }
}