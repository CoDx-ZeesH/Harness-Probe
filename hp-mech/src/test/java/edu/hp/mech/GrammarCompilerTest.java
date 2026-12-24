package edu.hp.mech;

import edu.hp.contracts.Ct1Enums.State;
import org.junit.jupiter.api.Test;

import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

class GrammarCompilerTest {

    @Test
    void compilesFreeAndConstrainedGrammars() {
        GrammarCompiler compiler = new GrammarCompiler();

        GrammarCompiler.ConstraintSpec free = compiler.compile(List.of("read_file", "write_file"), State.A);
        assertEquals("none", free.grammarKind());
        assertEquals("", free.grammar());

        GrammarCompiler.ConstraintSpec constrained = compiler.compile(
                List.of("read_file", "write_file", "read_file"),
                State.B
        );
        assertEquals("gbnf", constrained.grammarKind());
        assertTrue(constrained.grammar().contains("tool-name ::= \"read_file\" | \"write_file\""));
    }
}