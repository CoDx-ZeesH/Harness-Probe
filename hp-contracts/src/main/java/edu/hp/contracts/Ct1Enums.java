package edu.hp.contracts;

public final class Ct1Enums {

    private Ct1Enums() {
    }

    public enum Split {
        calib,
        probe,
        eval,
        s4
    }

    public enum State {
        A,
        B
    }

    public enum Mechanism {
        schema,
        parser,
        decoding
    }

    public enum ConfigId {
        H0,
        schema_B,
        parser_B,
        decoding_B,
        inter_PB_DB
    }

    public enum ExecutionMode {
        mock,
        real_inference
    }

    public enum SliceId {
        w1_files,
        w2_calendar,
        w3_inventory,
        w4_ledger,
        ood_hospital,
        ood_smarthome,
        smoke_toy,
        bfcl_mt
    }

    public enum Lineage {
        qwen,
        llama,
        gemma,
        smollm,
        phi
    }

    public enum FailureReason {
        format_budget,
        step_limit,
        context_overflow,
        goal_unmet,
        side_effect
    }
}