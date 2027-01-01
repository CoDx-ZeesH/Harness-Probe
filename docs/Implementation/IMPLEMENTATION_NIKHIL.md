# Implementation Plan: Nikhil Wadhwani

**Project:** Harness-Probe (28_CS_4G_17) · **Baseline:** 1.0 · **Plan date:** 19 December 2026
**Role:** Agent harness, mechanisms, worlds, episode execution · **Derived from:** `IMPLEMENTATION_MASTER_PLAN.md` (tasks R0-N*, R1-N*, R2-N*, R4-N1, shared tasks)

---

## 0. How to Use This Plan

- **Interfaces** come only from CT-1 to CT-5 (`CT-n §x`). Behaviour of the loop, mechanisms and oracle is CT-2. Do not add fields, codes or behaviour; raise a change request.
- **Sequencing and ownership** come from the master plan; task IDs are the master plan's.
- **Confirmed** = stated by the register, a contract, the specification or `ARCHITECTURE.md`. **Rec.** = recommendation of this plan; you may change it and record the change here.
- Where `ARCHITECTURE.md` §8 (flowchart) differs from CT-2, CT-2 wins: the step limit is checked after **every** model call (C2-D-1), not only after tool calls.

**Decisions that shape this plan (approved 19 Dec 2026)**

| # | Decision |
|---|---|
| N-1 | You build the shared world framework once (spec loading, seeded RNG, round-robin numbering, allocation checks, oracle-validity harness) and the generic `TaskGenerator` and `StateOracle` engines, by W4. Other world owners write only world-specific state, tools, templates and matching rules |
| N-2 | You define, in `hp-mech`, one canonical text of a call or final action and one action equality rule. Prefixes, the P5 target text, `matches_gold` and `steps_on_gold_prefix` all use them. Frozen at IC-1 (now listed in CT-2 §11) |
| N-3 | Workload relief: Namrata writes `PromptParityTest` and the `GoldenMalformed100Test` cases from your 10 categories; Sachin writes the fake episode runner; `CalendarEnv` stays in R4. You keep ownership and review |
| N-4 | `smoke_toy` is minimal: one or two tools, a few deterministic tasks, through `SandboxEnv`; no full allocation or oracle suite |

---

## 1. Scope

### 1.1 Yours

| Area | Components | Master plan tasks |
|---|---|---|
| Shared types | CT-2 records and `SandboxEnv` in `hp-contracts` (content; Sachin reviews) | R0-N2, R1-N1 |
| Mechanisms | `PromptAssembler`, `SchemaRenderer`, `RoleFoldAdapter`, `OutputParser`, `GrammarCompiler`, `GbnfEmitter`; canonical action text and equality | R2-N1–N3, R1-N5 |
| Authored content | `configs/prompts.yaml`, wrapper templates, Schema B syntax, Jackson 3 flags, State B coercion list, 10 fault categories | R1-N2, R1-N3 |
| World framework | Spec loading, RNG, numbering, allocation checks, oracle-validity harness, `TaskGenerator`, `StateOracle` | R1-N4 |
| Worlds | `smoke_toy`, `FilesEnv`, `CalendarEnv` and their YAMLs | R0-N1, R1-A3, R2-N4, R4-N1 |
| Execution | `EpisodeRunner`; episode content formats (`parsed_json`, `final_state_diff`, `steps_on_gold_prefix`) | R2-N5 |
| Proofs | Mock 1 and Mock 2 with Sachin | R2-A2 |
| Reviews | `InventoryEnv`, `LedgerEnv` (Namrata); `hp_bfcl` (Zeeshan); `PromptParityTest`, golden cases (Namrata) | — |
| Later | EXP-1 support; oracle fixes during R5 and after QA | R3-A1, R5 |

### 1.2 Not yours

| Item | Owner | Touchpoint |
|---|---|---|
| CT-1 types, canonical JSON, hashes, config loaders | Sachin | You use them; `prompts_sha256` is computed by Sachin's code over your file |
| `RolloutBatchRunner`, `RunService`, cache, storage, provenance | Sachin | The runner calls your `EpisodeRunner`; storage persists your outcome |
| `InferenceClient`, Python service | Sachin, Zeeshan | You receive replies through an interface Sachin provides |
| `ProbeEngine`, `PrefixExtractor`, item scoring | Namrata | She calls your `PromptAssembler`, `OutputParser`, canonical text, equality |
| Worlds 3–4, S4 worlds | Namrata; Zeeshan, Sachin | They build on your framework |
| Model verification, `GrammarLiveTest` runs | Zeeshan | Tells you each model's constraint kind and `supports_system_role` |

---

## 2. Module and Package Map

| Module | Package | Your classes (Confirmed names) | Rec. helpers |
|---|---|---|---|
| `hp-contracts` | `edu.hp.contracts` | `Task`, `GoldStep`, `ToolDef`, `ParamDef`, `ToolObs`, `OracleResult`, `MechanismConfig` (content), `SandboxEnv` | Parsed-action type (call / final / parse failure) |
| `hp-mech` | `edu.hp.mech` | `PromptAssembler`, `SchemaRenderer`, `RoleFoldAdapter`, `OutputParser`, `GrammarCompiler`, `GbnfEmitter` | Canonical action renderer; action comparator; prompt-config holder |
| `hp-worlds` | `edu.hp.worlds`, `edu.hp.gen` | `TaskGenerator`, `StateOracle`, `FilesEnv`, `CalendarEnv` | World-spec loader; seeded RNG wrapper; allocation checker; oracle-validity harness; `smoke_toy` world |
| `hp-engine` | `edu.hp.rollout` | `EpisodeRunner` | Defect exception type for `RunService` |

Constraints (Confirmed): `hp-mech` and `hp-worlds` have no Spring dependency; `hp-mech` does not know world internals, execute tools or count steps; worlds do not know prompts, parsing, models or HTTP (CT-2 §3). All loop rules live in `EpisodeRunner` only.

---

## 3. How the Three Switches Stay Consistent

| Rule | Status |
|---|---|
| `MechanismConfig` carries the three states (`schema`, `parser`, `decoding`); `config_id` is only its label, one-to-one (CT-1 §8.1) | Confirmed |
| Every mechanism class reads **only** its own switch from `MechanismConfig`, never `config_id` | Rec. (prevents state/identity mixing; `CT4-T03` checks the data side) |
| `PromptAssembler.build(toolDefs, history, mechanismConfig, promptConfig, supportsSystemRole, constraintKind)` is the sole builder; it returns post-fold messages and the constraint | Confirmed inputs and outputs (CT-2 §6.6); `constraintKind` as an explicit input is Rec. (it is per model, CT-2 derived D4) |
| `OutputParser.parse(rawText, mechanismConfig.parser, toolDefs)` is the sole parser | Confirmed role; signature Rec. |
| The same classes serve `EpisodeRunner` and `ProbeEngine`; a history from a live episode and one from a gold prefix are treated identically | Confirmed (CT-2 §6.7) |
| Gold prefixes enter the history as canonical action text (N-2) | Approved |
| `PromptParityTest`: same history → byte-identical messages and constraint for both callers | Confirmed test; written by Namrata (N-3) |

Switch summary (Confirmed, CT-2 §6):

| Switch | A | B | Class |
|---|---|---|---|
| Schema | Full multi-line JSON Schema block per tool | One-line TypeScript-style signature per tool; round-trips to `ToolDef` | `SchemaRenderer` |
| Parser | Strict JSON, no repairs | Single outer fence strip; `True/False/None` outside strings; lenient quotes; trailing commas; lossless schema-guided coercion; brace balancing OFF; no fuzzy names | `OutputParser` |
| Decoding | No constraint | Flat-union `oneOf` (each tool + `final`) as `json_schema`; mechanically emitted GBNF fallback; never both | `GrammarCompiler`, `GbnfEmitter` |

---

## 4. Components

### C1. CT-2 Records and `SandboxEnv` (R0-N2, R1-N1) · Weeks 2–3

**Purpose.** Shared immutable types for worlds, mechanisms and execution (handoff H5).

**Steps**
1. Wait for Sachin's CT-1 enums and identifiers (H1).
2. Records carrying the information in CT-2 §4.3 (`Task`), §4.2/§4.3 (`GoldStep`), §5.1 (`ToolDef`, `ParamDef`: name, parameters, type, required flag, enum values), §5.3 (`ToolObs`: error flag, error code, content), §7.3 (`OracleResult`: success, targets matched and total, protected records modified, oracle verdict, final-state difference). Field names: yours (CT-2 C2-D-6).
3. `SandboxEnv` with the four capabilities: initialize from a task, tool definitions, execute, state access (current and initial) (CT-2 §5.1).
4. `MechanismConfig` content per CT-1 §8.1.
5. Rec.: a parsed-action type with three cases (call, final, parse failure) used by `OutputParser` and `EpisodeRunner`.

**Acceptance.** Compiles; ArchUnit green; reviewed by Sachin; Namrata and Sachin can code against it (W3).

### C2. Shared World Framework (R1-N4) · Weeks 3–4

**Purpose.** One implementation of what every world needs (N-1).

**Steps**
1. World-spec loader for `configs/worlds/<slice_id>.yaml` with `schema_version`, `snake_case`, rejection of unknown fields (CT-1 §3). Required information: CT-2 §4.2. Layout: yours, published to world owners by W3.
2. Seeded RNG wrapper: explicitly named algorithm, seeded only by `task_seed` (CT-1 §4.5); no platform default, no wall clock (CT-2 §4.5).
3. Round-robin numbering: `task_index = instance_index × T + template_index`; `template_id = <slice_id>-t<nn>`; `task_id` via Sachin's CT-1 helper (C2-D-3, CT-2 §4.4).
4. Allocation checker: per template 2 calib / 6 probe / 5 eval (core); tiers 1–3 with gold-call counts; 30% of Tier 3 two-turn; ≥ 25 probe tasks with ≥ 3 gold steps; disjoint splits; S4 50 tasks all `s4` → `WRL_ALLOCATION_INVALID`, `WRL_TASK_OVERLAP`.
5. Oracle-validity harness: Gold-Pass, Random-Fail (random-action baseline: yours, CT-2 §11), Byte-Identical Determinism, Side-Effect Detection; wired to `hp generate --all --verify-oracle` (Sachin's CLI calls it) → `WRL_NONDETERMINISTIC`, `WRL_ORACLE_TEST_FAILED`.
6. Rec.: an abstract world base that implements `SandboxEnv` bookkeeping (initial-state snapshot, deterministic ordered collections, atomic tool application) so each world only adds tools and state.

**Edge cases.** Atomic tool calls (derived D3): a failing call leaves state unchanged — enforce in the base by applying changes to a copy. No unordered iteration in state serialization.
**Tests.** `CT2-T09`, `CT2-T10`, `CT2-T11` (framework part).
**Acceptance.** `smoke_toy` and `FilesEnv` run on it; Namrata, Zeeshan and Sachin confirm it covers their worlds (W4).

### C3. `TaskGenerator` (R1-N4) · Weeks 3–4

**Purpose.** Generic engine producing tasks from a world spec and `task_seed` (CT-2 §4.3).

**Steps.** For each (`slice_id`, `split`): iterate in round-robin order; derive `task_seed`; ask the world's template code for parameters, initial state, user message(s), goal, protected records, gold trajectory; build `Task`. Never call the model.
**Edge cases.** Two-turn tasks carry two user messages; gold trajectory ends with a final action; S4 `T` is the world's own template count.
**Tests.** `CT2-T09` (numbering), determinism (`CT2-T07` part).
**Acceptance.** Same spec and seed → byte-identical task.

### C4. `StateOracle` (R1-N4) · Weeks 3–4

**Purpose.** Grade final state (CT-2 §7).

**Steps**
1. Inputs: goal and protected records (task), initial and final state (world), `terminated_properly` (`EpisodeRunner`).
2. `success` iff every goal target matches, no protected record modified, and terminated properly (CT-2 §7.1). The answer text is never read.
3. Outputs: targets matched and total, protected records modified, oracle verdict (`goal_unmet`, `side_effect` or none; precedence in CT-2 §9), final-state difference.
4. Goal matching and "record modified" come from each world's rules (CT-2 §11); the engine calls them.

**Edge cases.** Called once per episode including abnormal endings (derived D5); after an abnormal ending, counts still computed, `success = false`.
**Tests.** `CT2-T07`, `CT2-T08` (oracle part).

### C5. `smoke_toy` (R0-N1) · Weeks 1–2

**Purpose.** Let EXP-0 and `hp smoke` run one episode on the stub and on a real server (N-4).
**Steps.** One or two tools; a handful of deterministic tasks; implements `SandboxEnv`; minimal YAML or code (Rec.: YAML, to exercise the loader early).
**Acceptance.** EXP-0 runs one episode end to end at IC-0. Rows are verification output only (`REC_SMOKE_IN_COLLECTION`).

### C6. `FilesEnv` (R1-A3, R2-N4) · YAML W4, code W4–6

**Purpose.** Core world 1 (`w1_files`, 7 tools per spec, `world_index = 0`).
**Steps**
1. Author `configs/worlds/w1_files.yaml`: state schema, full tool inventory (authoritative over the spec's summary, CT-2 §4.1), error codes, 10 templates with tiers, goals, protected records, gold trajectories, two-turn rounding (Rec.: round to nearest, stated in the YAML).
2. Implement on the framework: model mistakes (unknown tool, missing/mistyped/invalid argument, domain violation) return error observations with world error codes, never exceptions (CT-2 §5.2, C2-D-4).
3. Run the oracle-validity harness.
**Reviewer.** Namrata.
**Tests.** `CT2-T07`, `T09`, `T10`, `T11` for w1.
**Acceptance.** `hp generate --all --verify-oracle` green for w1; 130 tasks.

### C7. `CalendarEnv` (R1-A3, R4-N1) · YAML W4, code W9–16

Same steps as C6 for `w2_calendar` (7 tools, `world_index = 1`). Reviewer Namrata. Must pass before IC-3.

### C8. Prompt Configuration (R1-N2) · Draft W2, freeze W4

**Purpose.** Every text that can influence model input, hashed into `prompts_sha256` (CT-1 §8).

**Steps**
1. Components: `system_prompt`, `format_rules`, `schema_b_syntax`, `parse_error_message` (identical in A and B, R1), `role_fold_separator`, plus every wrapper (tool-result wrapper, parse-error notice wrapper, any other harness text) (CT-2 §6.6). Task text is task data, not a component.
2. Draft by W2 → Namrata review → freeze W4 (IC-1). After freeze: change requests only; any change changes `prompts_sha256` and blocks comparison with old data.
3. The component list is fixed (CT-1 §8.2, decided 2027-01-02): the five above plus `tool_result_wrapper` and `parse_error_wrapper`. Only the texts are still to be written.

**Acceptance.** File loads with Sachin's loader; hash stable in Java and Python (`CT1-T08`).

### C9. `SchemaRenderer` (R2-N1) · Weeks 3–4

**Purpose.** Render tools as Schema A or Schema B (CT-2 §6.3).
**Steps.** A: multi-line JSON Schema block per tool. B: one-line TypeScript-style signature per tool, syntax defined in `schema_b_syntax` (Rec.: `name(arg: type, opt?: type)` with enums as literal unions; yours to fix at IC-1). Write a Schema B parser for the test only.
**Tests.** `CT2-T04` `SchemaEquivalenceTest`: 100% identical names, types, required flags, enums after round trip, over every tool of every world.

### C10. `OutputParser` and the Fault Set (R2-N1, R1-N3) · Weeks 3–5

**Purpose.** Raw text → call, final or parse failure (CT-2 §6.4).

**Steps**
1. Shape: `{"action":"call","name":..,"arguments":{..}}` or `{"action":"final","answer":".."}` (CT-2 §6.1). Shape details (absent `arguments`, extra fields): yours, frozen at IC-1.
2. State A: Jackson 3 strict (`FAIL_ON_TRAILING_TOKENS`), no repairs, no coercion.
3. State B: strip a single outer code fence; normalize `True/False/None` outside strings; lenient quotes; trailing commas; lossless coercion guided by `ToolDef` (e.g. `"5"` → `5` for integer). Brace balancing OFF. No fuzzy tool names.
4. Never check tool existence or argument validity (C2-D-4). Unknown tool name: no coercion, pass through.
5. Never throw on model output. Expose raw text and parsed action.
6. Separate immutable `JsonMapper` builders for A and B (Confirmed technique, `ARCHITECTURE.md` §2).
7. Define 10 fault categories (Rec. candidates drawn from the rules above: outer fence; double or inner fence; Python literals; single quotes; trailing commas; string-typed numbers; unbalanced braces; trailing text after JSON; missing `action` or wrong shape; misspelled tool name). Namrata writes 10 cases per category (N-3).

**Tests.** `CT2-T02`, `CT2-T03` (`GoldenMalformed100Test`, expected A and B result per case).
**Acceptance.** Every case gives its expected result in both states; unbalanced braces and misspelled names never "repaired".

### C11. `GrammarCompiler` and `GbnfEmitter` (R2-N2) · Weeks 4–5

**Purpose.** Decoding B constraint (CT-2 §6.5).
**Steps**
1. `GrammarCompiler`: flat union JSON Schema, `oneOf` one branch per tool (name const, arguments schema from `ToolDef`) plus a `final` branch. Built from `ToolDef`, independent of Schema A/B rendering.
2. `GbnfEmitter`: GBNF generated mechanically from the same `ToolDef`; never hand-written.
3. Output exactly one constraint: `none` (State A), `json_schema` or `gbnf` (State B, per model constraint kind). Never both (CT-3 rejects it).
4. Rec.: a test that the schema and the grammar accept and reject the same fixture set.
**Tests.** Unit tests above; `CT2-T05` `GrammarLiveTest` run by Zeeshan in W6 on real models.

### C12. `RoleFoldAdapter` and `PromptAssembler` (R2-N3) · Weeks 4–5

**Purpose.** Build the messages for one model call (CT-2 §6.6).
**Steps**
1. Assemble: system prompt with `format_rules`; tool schemas from `SchemaRenderer`; history (user messages, raw assistant replies, tool results and parse-error notices as **user** messages, wrapped by prompt components).
2. `RoleFoldAdapter`: if `supports_system_role` is false, fold the system prompt into the first user message with `role_fold_separator`.
3. Attach the constraint from C11.
4. Deterministic output (no maps without fixed order).
**Inputs.** `supports_system_role` and constraint kind come from the run manifest (CT-3 derived 6.8, CT-4 derived 6.7); test with both values until W6.
**Tests.** `CT2-T06` `PromptParityTest` (Namrata). **Handoff.** H8 to Namrata by W5.

### C13. Canonical Action Text and Equality (R1-N5) · Weeks 3–4

**Purpose.** One rendering and one comparison for every place that meets a gold step (N-2).
**Steps**
1. Canonical text of a call and a final action (Rec.: compact JSON in the CT-2 §6.1 protocol with a fixed key order).
2. Equality: tool name exact; arguments equal after normalizing each value to its `ToolDef` type (Rec.: key order ignored; missing optional argument not equal to an explicit default unless the world spec says so — decide and fix in fixtures).
3. Fixtures shared with Namrata (prefixes, P5 `target_text`) and Zeeshan (review).
**Acceptance.** Frozen at IC-1; used unchanged by `PrefixExtractor`, P5, `matches_gold` and `steps_on_gold_prefix`.

### C14. `EpisodeRunner` (R2-N5) · Weeks 4–6

**Purpose.** Run one episode by CT-2 §8 and produce its outcome.

**Inputs.** Task, `MechanismConfig`, model, sampling, `replicate_id`, fresh world (from `RolloutBatchRunner`), model properties (`supports_system_role`, constraint kind), and a reply provider from Sachin (cache + `InferenceClient`; stub in tests).

**Steps (CT-2 §8.3, in order)**
1. Per user turn: append user message; `steps_in_turn = 0`.
2. Build messages and constraint (C12); request a reply; increment `steps_in_turn`, `steps`.
3. `finish_reason = length` → parse failure (R5); else parse (C10).
4. Parse failure: `format_errors++`, `consecutive_parse_failures++`; append raw reply, then the parse-error message as user; if 2 → `format_budget` (R2).
5. Call: reset counter (R3); append raw reply; execute in world; error observation → `tool_errors++`; append observation as user (R6).
6. Final: reset counter; append raw reply; last turn → normal end, `terminated_properly = true` (R7); else next turn.
7. If not ended and `steps_in_turn == 8` → `step_limit` (C2-D-1). Reply handling precedes the limit check (derived D1).
8. Context overflow reported by the reply provider → end as `context_overflow` (derived D2).
9. Two-turn: abnormal ending in turn 1 ends the episode (C2-D-2).
10. On any ending: call `StateOracle` once; set `failure_reason` by CT-2 §9 precedence.
11. History holds raw replies only (R8).

**Outputs.** The CT-2 §8.7 information, as the content fields of `EpisodeLogRecord` and its turns (CT-4 §4.2). Provenance, `run_id`, `exp_id` are filled by Sachin's side (Rec. split).

**Error handling**
- Model mistakes never throw.
- Infrastructure failure from the reply provider: propagate; produce no outcome (CT-2 §8.6).
- Exception from world, oracle or mechanism code: wrap in a defect type carrying the component name and task, so `RunService` emits `INTERNAL_DEFECT` (CT-5 C5-D-2) (wrapper type Rec.).

**Tests.** `CT2-T01` `LoopRulesTest` (every row of CT-2 §8.8), `CT2-T08` `FailureReasonTest`, `CT2-T12` mock proofs with Sachin.
**Acceptance.** Mock 1: Δparser = +0.400 ± 0.005; Mock 2 inside the 99% interval of 0.84(L+1) (spec §16.1). Handoff H9 by W5.

### C15. Episode Content Formats (R2-N5) · Weeks 4–6

| Item | Rule |
|---|---|
| `parsed_json` (CT-4 §4.2) | The parsed action after State B repairs; Rec.: the canonical action text of C13. Documented in `contracts/` |
| `final_state_diff` (CT-4 §4.2) | Differences between initial and final state, plus per-target and per-protected-record results. Format yours (Rec.: list of changed paths with before/after values); stable for the whole run |
| `steps_on_gold_prefix` (CT-4 derived 6.3) | Leading model calls whose parsed action equals the next gold step (C13 equality), stopping at the first difference |
| `targets_total` | From the oracle (CT-2 §7.3) |

**Tests.** `CT4-T10` (with Sachin).

---

## 5. Implementation Sequence

`●` independent · `◐` needs another member first · `◆` integration point

| Week | Work | Waits on |
|---|---|---|
| 1 | ● Draft prompt components; ● `smoke_toy` design; ● Schema B syntax draft | — |
| 2 | ◐ C1 records (Sachin's CT-1 types); ● C5 `smoke_toy`; ● C8 prompt draft to Namrata; ◆ **IC-0** | H1 |
| 3 | ● C1 final (H5); ● C2 framework; ● C9, C10 start; ● C13; ● fault categories to Namrata; ◆ **IC-1** contracts | Sachin review |
| 4 | ● C3, C4 engines; ● C6 and C7 YAMLs; ● C8 freeze; ● C11; ◆ **IC-1** content (prompts, world specs) | World owners' YAMLs |
| 5 | ● C12 (H8 to Namrata); ● C14 on the stub (H9 to Sachin); ● C6 code | Stub (H3) |
| 6 | ◐ mock proofs (Sachin's runner); ◐ `PromptParityTest`, golden cases (Namrata); ● C15; ◆ **W6 Core Gate** | — |
| 7–8 | ◐ EXP-1 support with real constraint kinds and `supports_system_role` (Zeeshan); ◆ **IC-2** | W6 benchmark |
| 9–16 | ● C7 `CalendarEnv`; ◐ review worlds 3–4; ◆ **IC-3** | — |
| 17–23 | Oracle fixes on demand; fixes after QA if agreement < 95% | QA results |

---

## 6. Handoffs

| # | Direction | What | Week |
|---|---|---|---|
| H1 | Sachin → you | CT-1 types, canonical JSON | 2 |
| H3 | Sachin → you | `ScriptedInferenceStub` | 2 |
| H5 | You → Namrata, Sachin | CT-2 records, `SandboxEnv` | 3 |
| — | You → world owners | World framework and YAML layout | 3–4 |
| H6 | You → all | Frozen `prompts.yaml` | 4 |
| H7 | World owners → you | World YAMLs | 4 |
| — | You → Namrata, Zeeshan | Canonical action text and equality fixtures | 4 |
| H8 | You → Namrata | `PromptAssembler`, `OutputParser` | 5 |
| H9 | You → Sachin | `EpisodeRunner` | 5 |
| H13 | Zeeshan → you | Constraint kind per model, `supports_system_role` | 6 |

---

## 7. Test Checklist

| Contract | Tests |
|---|---|
| CT-2 | `T01`, `T02`, `T03` (cases by Namrata), `T04`, `T06` (written by Namrata), `T07`, `T08`, `T09`, `T10`, `T11`, `T12` (with Sachin); `T05` run by Zeeshan |
| CT-1 | `T02` (`MechanismConfig`), `T08` (prompts hash; with Sachin and Zeeshan) |
| CT-4 | `T10` (turn transcript content, with Sachin) |
| Other | ArchUnit (no Spring in `hp-mech`, `hp-worlds`) |

---

## 8. Deliverables and Acceptance

| By | Deliverable | Accepted when |
|---|---|---|
| IC-0 (W2) | `smoke_toy`; prompt draft | EXP-0 runs one episode on stub and real server |
| IC-1 (W3–4) | CT-2 records; frozen prompts; Schema B syntax; parser flags; fault categories; world framework; canonical text and equality; w1 and w2 YAMLs | All reviewed; ArchUnit green; YAMLs pass allocation checks |
| W6 | All of `hp-mech`, `TaskGenerator`, `StateOracle`, `FilesEnv`, `EpisodeRunner` | `CT2-T01`–`T04`, `T06`–`T12` green (w1); mock proofs green |
| IC-2 (W8) | EXP-1 runs on World 1 with real models | 120 episodes recorded with correct outcomes |
| IC-3 (W16) | `CalendarEnv` | `CT2-T07` green; worlds 3–4 reviewed |

---

## 9. Decisions and Open Items You Own or Track

### 9.1 Derived rules to confirm by W3 (CT-2 §12; all confirmed 2027-01-02 by Zeeshan)

| Rule | Summary |
|---|---|
| D1 | Reply handled first, then the step limit (2nd parse failure on call 8 → `format_budget`) |
| D2 | Context overflow ends the episode as `context_overflow`, scored as model failure |
| D3 | Tool calls are atomic |
| D4 | One constraint kind per model across all Decoding B rollouts and probes |
| D5 | Oracle called once per episode, including abnormal endings |
| CT-4 6.3 | `steps_on_gold_prefix` definition (with Zeeshan) |
| CT-3 6.8 | `supports_system_role` from `model_verify` (with Zeeshan) |

### 9.2 Open items (decided 2027-01-02 by Zeeshan, except the canonical action text)

The decisions are in [DECISIONS.md](../DECISIONS.md). The canonical action text and equality are still set by the code that implements them. World data is ASCII only.

| Item | Role | Due |
|---|---|---|
| CT-1 OD-6, CT2-OP-7 (prompt components) | Owner | W4 |
| Canonical action text and equality (CT-2 §11) | Owner | W4 |
| CT2-OP-3 (S4 structure) | Framework must support it; decided by Zeeshan and Sachin | W4 |
| CT2-OP-2 (constraint kind recording) | Consume the run-manifest value (CT-4 derived 6.7) | W6 |

---

## 10. Risks

| Risk | Effect | Mitigation |
|---|---|---|
| Your W3–6 load is the highest in the team | W6 gate and IC-2 slip | N-3 relief; order C1 → C2 → C10 → C12 → C14; hand off H8 and H9 the day they work on the stub |
| Prompt wording changes after W4 | All hashes change; earlier data not comparable | Freeze at IC-1; no "small fixes" without a change request |
| Schema B cannot round-trip some parameter type | `SchemaEquivalenceTest` fails | Restrict the syntax early; run the test over every world's tools as soon as each YAML exists |
| A model needs GBNF and the emitter differs from the schema | Decoding B data unreliable | Schema-versus-grammar equivalence fixtures (C11) |
| World framework late | Three other worlds blocked | Publish the YAML layout in W3 even before the engines are complete |
| QA below 95% in R5 | Oracle fix and regenerated runs | Strong Side-Effect and Gold-Pass tests; review worlds 3–4 carefully |
