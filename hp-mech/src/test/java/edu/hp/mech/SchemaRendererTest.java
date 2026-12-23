package edu.hp.mech;

import edu.hp.contracts.Ct1Enums.State;
import org.junit.jupiter.api.Test;

import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class SchemaRendererTest {

    @Test
    void rendersSchemaAAndSchemaBForToolSpec() {
        SchemaRenderer renderer = new SchemaRenderer();
        SchemaRenderer.ToolSpec tool = new SchemaRenderer.ToolSpec(
                "read_file",
                "Reads a file",
                List.of(
                        new SchemaRenderer.ParamSpec("path", "string", true, List.of()),
                        new SchemaRenderer.ParamSpec("mode", "string", false, List.of("raw", "lines"))
                )
        );

        String schemaA = renderer.render(tool, State.A);
        assertTrue(schemaA.contains("Tool: read_file"));
        assertTrue(schemaA.contains("\"required\": [\"path\"]"));
        assertTrue(schemaA.contains("\"enum\": [\"raw\", \"lines\"]"));

        String schemaB = renderer.render(tool, State.B);
        assertEquals("read_file(path: string, mode?: \"raw\" | \"lines\"): object", schemaB);
        assertFalse(schemaB.contains("\n"));
    }
}