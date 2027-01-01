# CT-2: Core Execution

**Project:** Harness-Probe (28_CS_4G_17) · **Baseline:** 1.0 · **Document date:** 18 December 2026
**Contract:** CT-2 (Priority P1) · **Contract major version:** 1 (`X-HP-Contract: 1`) · **Depends on:** CT-1
**Document status:** Decisions C2-D-1 to C2-D-6 are **frozen**. The derived rules in Section 12 were confirmed, and the items in Section 13 decided, on 2027-01-02.

---

## Who this document is for

This is the developer-facing contract for how worlds, tools, the harness mechanisms, the agent loop and the oracle work together during rollouts and probes. It fixes **information, behaviour and responsibilities**. It deliberately does not fix field names, class signatures, YAML layouts or algorithms where the implementing owner is meant to decide (C2-D-6, Section 11).

| Reader | What to use it for |
|---|---|
| **Nikhil** (maintainer: harness, worlds 1-2, `EpisodeRunner`, `StateOracle`, `TaskGenerator`) | Everything. Primary maintainer of §4 to §9. |
| **Namrata** (reviewer: `ProbeEngine`, worlds 3-4) | Mechanism reuse by probes (§6.7), world rules (§4), oracle outputs consumed by Tab 3 (§7.3). |
| **Sachin** (`RolloutBatchRunner`, storage, `InferenceClient`; Smart-Home world) | The `EpisodeRunner` boundary (§3), episode outputs handed to storage (§8.7), infrastructure failure handling (§8.6). |
| **Zeeshan** (Python, analysis; Hospital world; approver) | Episode outputs analysed in Python (§8.7), failure reasons (§9), S4 world rules (§4.1). |
| **Authors of CT-3 to CT-5** | Shared behaviour to reference, not redefine. |

**How to read the status labels**

- **Frozen:** confirmed decision. May change only through change control (§14).
- **Derived:** follows from the Master Specification, `ARCHITECTURE.md` or CT-1 but was not explicitly confirmed. Listed in §12.
- **Implementer-defined:** the contract fixes the requirement and the tests. The owner chooses the exact form (§11).
- **OPEN:** not decided. No item has this status since 2027-01-02 (§13).

---

## 0. Decision Summary

| ID | Frozen decision | Section |
|---|---|---|
| C2-D-1 | The step limit is checked after **every** model call, whether or not the reply parsed. A valid tool call on the last allowed call is still executed, then the episode ends as `step_limit`. A parsed `final` on the last allowed call is a normal ending. | §8.3, §8.4 |
| C2-D-2 | If a two-turn task ends abnormally in turn 1, the episode ends there. Turn 2 is never played. | §8.5 |
| C2-D-3 | Tasks are numbered round-robin across templates: `task_index = instance_index × T + template_index`, where `T` is the number of templates in the world (10 for the core worlds). | §4.4 |
| C2-D-4 | The parser checks JSON syntax and the call/final shape only. Unknown tool names and missing, mistyped or invalid arguments reach the world and return a **tool error**. They are not format errors and do not use the parse-failure budget. | §6.4, §5.2 |
| C2-D-5 | `failure_reason` gains two values, `goal_unmet` and `side_effect`. Abnormal endings take priority, then `goal_unmet`, then `side_effect`. `null` on success. | §9 |
| C2-D-6 | Exact schemas are decided by the implementing owner. This contract fixes the information, behaviour, responsibilities and tests. | §11 |

**Closed CT-1 item:** C2-D-5 closes CT-1 OD-1 (`failure_reason` set and precedence).
**Contribution to CT-1 OD-6:** the prompt components that CT-2 requires beyond those listed in CT-1 §8.2 are stated in §6.6. The complete list is in CT-1 §8.2 (decided 2027-01-02).

---

## 1. Purpose and Scope

**Purpose:** define what happens between "an episode (or probe) is requested for a task and configuration" and "a graded result exists", and who is responsible for each part.

**In scope**

| Area | Section |
|---|---|
| World structure, tasks, seeds, goals, reset, determinism | §4 |
| Tool execution and tool results | §5 |
| Schema A/B, Parser A/B, Decoding A/B, prompt assembly | §6 |
| Oracle and success criteria | §7 |
| Agent loop, termination, step limits, context overflow | §8 |
| Failure reasons | §9 |

**Out of scope (referenced only)**

| Topic | Owner |
|---|---|
| Identifiers, enums, provenance, `MechanismConfig` and its five configurations, `prompts_sha256`, sampling configuration, `comparability_key` | CT-1 |
| HTTP APIs, `POST /v1/generate`, error envelope, `CONTEXT_OVERFLOW`, `finish_reason` values, BFCL bridge | CT-3 |
| Probe definitions, prefix extraction, item scoring, Parquet and DuckDB layouts, response cache layout, QA ratings | CT-4 |
| Run states, run events, CLI exit-code semantics, `UnitRow`, analysis outputs | CT-5 |

**Reference order:** Data Contract Register, then CT-1, then the Master Implementation Specification, then `ARCHITECTURE.md`.

---

## 2. Ownership and Responsibilities

| Section | Maintainer | Reviewer | Contributors |
|---|---|---|---|
| §4 Worlds and tasks | Nikhil | Namrata | World owners (below) |
| §5 Tools | Nikhil | Namrata | World owners |
| §6 Mechanisms and prompt assembly | Nikhil | Namrata | None |
| §7 Oracle | Nikhil | Namrata | World owners |
| §8, §9 Agent loop and failure reasons | Nikhil | Namrata | Sachin (storage hand-off) |

| World | Implementation owner | Reviewer |
|---|---|---|
| `w1_files`, `w2_calendar` | Nikhil | Namrata |
| `w3_inventory`, `w4_ledger` | Namrata | Nikhil |
| `ood_hospital` | Zeeshan | Sachin |
| `ood_smarthome` | Sachin | Zeeshan |

- World owners author their world's specification and tasks. Nikhil maintains this contract and the shared engine pieces.
- Zeeshan approves cross-component decisions. Approval does not replace technical review.
- Any change to `contracts/`, `hp-mech` or `hp-worlds` requires review by a second team member. While no teammate can review, the rule in CT-1 §16.2 applies.

---

## 3. Component Boundaries

| Component | Module | Owner | Responsibility | Must not |
|---|---|---|---|---|
| World implementations (`SandboxEnv`), `TaskGenerator`, `StateOracle` | `hp-worlds` | Nikhil, world owners | Hold world state, execute tools, generate tasks, grade final state | Know about prompts, parsing, models or HTTP |
| `PromptAssembler`, `SchemaRenderer`, `RoleFoldAdapter`, `OutputParser`, `GrammarCompiler`, `GbnfEmitter` | `hp-mech` | Nikhil | Build prompts and constraints, parse replies | Depend on Spring or on world internals. Execute tools. Count steps |
| `EpisodeRunner` | `hp-engine` (rollout package) | Nikhil | Run the loop in §8 for one episode. Keep all counters. Decide termination. Combine mechanism, world and oracle results into the episode outcome | Choose concurrency. Talk HTTP directly |
| `RolloutBatchRunner` | `hp-engine` | Sachin | Schedule episodes, bound concurrency to the profile's slots, hand each episode its own world instance | Contain loop rules |
| `InferenceClient`, `CacheService` | `hp-engine` | Sachin | Deliver one model reply per request (CT-3, CT-4) | Interpret replies |
| `ProbeEngine` | `hp-engine` | Namrata | Reuse the `hp-mech` classes for single-turn probes (CT-4) | Re-implement prompting or parsing |
| Shared records and `SandboxEnv` interface | `hp-contracts` | Sachin (module), Nikhil (content of CT-2 types) | Immutable types shared across modules | Contain logic |

**Rules (frozen)**

- Dependencies flow `hp-app → hp-engine → (hp-mech, hp-worlds) → hp-contracts`. `hp-mech` and `hp-worlds` have no Spring dependency.
- All rules R1 to R8 live in `EpisodeRunner` and nowhere else.
- Rollouts and probes use the same `hp-mech` classes (zero skew, §6.7).
- Java owns all of this contract. Python is not involved except as the service behind `InferenceClient`.

**Information flow for one episode**

1. `RolloutBatchRunner` gives `EpisodeRunner` a task, a `MechanismConfig` (CT-1 §8.1), the model, the sampling configuration, `replicate_id` and a fresh world instance.
2. For every turn, `EpisodeRunner` asks `hp-mech` for the messages and constraint, obtains a reply through the engine (CT-3, CT-4), asks `hp-mech` to parse it, and executes any call in the world.
3. When the episode ends, `EpisodeRunner` asks `StateOracle` for one verdict and assembles the episode outcome (§8.7).
4. Storage, caching and Parquet export are CT-4.

---

## 4. Worlds and Tasks

### 4.1 World set

| `slice_id` | Class | Role | Tasks | Tools (as stated in the Master Specification) |
|---|---|---|---|---|
| `w1_files` | `FilesEnv` | Core | 130 | 7 |
| `w2_calendar` | `CalendarEnv` | Core | 130 | 7 |
| `w3_inventory` | `InventoryEnv` | Core | 130 | 8 |
| `w4_ledger` | `LedgerEnv` | Core | 130 | 6 |
| `ood_hospital` | `OodHospitalEnv` | S4 | 50 | 6 to 8, set by the world owner |
| `ood_smarthome` | `OodSmartHomeEnv` | S4 | 50 | 6 to 8, set by the world owner |

- All worlds are deterministic, in-memory and contain no external calls.
- The tool lists in the Master Specification are short summaries and do not always add up to the stated counts. The authoritative tool inventory of each world is its world specification (§4.2).
- World data, tool names and gold calls use ASCII characters only, because a character split across tokens cannot be scored by P5 (decided 2027-01-02).
- S4 worlds are external evaluation only (CT-1 D-2). Their tasks all use `split = s4`.

### 4.2 World specification

Each world owner authors one world specification file, `configs/worlds/<slice_id>.yaml`, before Week 4 (IC-1). It follows the YAML conventions in CT-1 §3 (`schema_version`, `snake_case`). The exact layout is implementer-defined (§11). It must contain, in some form:

| Information | Used by |
|---|---|
| The state schema of the world | World implementation, oracle |
| Every tool: name, parameters (type, required flag, enum values), result description | `SchemaRenderer`, `GrammarCompiler`, parser, world |
| Error codes and their meaning | World, tool results |
| The task templates (10 for each core world), each with a tier | `TaskGenerator` |
| For each template: how task parameters are drawn from `task_seed`, how the initial state is built, the user message(s), the goal, the protected records, and the gold trajectory | `TaskGenerator`, oracle, `PrefixExtractor` |

Validation: a world specification that does not satisfy CT-1 §3, or whose allocation violates §4.4, fails with `CFG_SCHEMA_INVALID` or `WRL_ALLOCATION_INVALID` (§10).

### 4.3 Task content

Every generated task carries this information. Exact field names are implementer-defined.

| Information | Source or rule |
|---|---|
| `task_id`, `slice_id`, `split` | CT-1 §4.1, §5 |
| `task_seed` | CT-1 §4.5 |
| `template_id`, `tier` | §4.4 |
| Initial state (or the means to build it deterministically) | World specification |
| User message for turn 1, and for turn 2 when the task has two turns | World specification |
| Goal: the state fields that must hold at the end and their expected values | World specification |
| Protected records: records that must not change | World specification |
| Gold trajectory: the ordered calls that reach the goal, ending with a final action | World specification |

The gold trajectory is used by the oracle validity tests (§7.5) and by prefix extraction (CT-4). It is never shown to the model.

### 4.4 Allocation, numbering and tiers

**Core worlds** have 10 templates. Each template yields 2 `calib`, 6 `probe` and 5 `eval` instances, giving 20, 60 and 50 tasks per world and 130 in total. The splits are disjoint: no task appears in two splits (`WRL_TASK_OVERLAP`).

**Numbering (C2-D-3).** In each (`slice_id`, `split`), `instance_index` counts instances of one template from 0 and `template_index` counts templates from 0:

`task_index = instance_index × T + template_index`, with `T` = number of templates in the world (10 for the core worlds).

Consequences, with `T = 10`:

| `split` | Instances per template | `task_index` range |
|---|---|---|
| `calib` | 2 | 0 to 19 |
| `probe` | 6 | 0 to 59 |
| `eval` | 5 | 0 to 49 |

- `task_index` never exceeds 99, as CT-1 §4.5 requires.
- `task_id` is `<slice_id>-<split>-<task_index, 3 digits>` (CT-1 §4.1), so `template_index = task_index mod T` and `instance_index = task_index div T`.
- Example: `w1_files-eval-023` is instance 2 of template 3. `EXP-1` takes the first 30 `eval` tasks by `task_index` (CT-1 §10.1), which are instances 0 to 2 of all ten templates, so every tier is covered.

**Template and tier identifiers**

| Identifier | Definition |
|---|---|
| `template_id` | `<slice_id>-t<template_index, 2 digits>`, e.g. `w1_files-t03` |
| `tier` | Integer `1`, `2` or `3` |

**Tiers (from the Master Specification)**

| Tier | Gold tool calls | Notes |
|---|---|---|
| 1 | 1 to 2 | |
| 2 | 3 to 4, chained | |
| 3 | 5 or more | 30% of Tier 3 tasks have a second user turn. The rounding rule is set by the world owner and written in the world specification |

- Each template has exactly one tier. The number of templates per tier is chosen by the world owner.
- At least 25 of the 60 `probe` tasks of each core world have 3 or more gold steps (needed for 25 middle prefixes). Violations fail with `WRL_ALLOCATION_INVALID`.

**S4 worlds.** Each has 50 tasks, all `split = s4`. Each has `T = 10` templates with 5 instances each: 3 templates of tier 1, 4 of tier 2 and 3 of tier 3 (CT2-OP-3, decided 2027-01-02). `task_index` runs from 0 to 49 and the formula above applies.

### 4.5 Determinism and reset

- Task generation is a pure function of the world specification and `task_seed`. The same inputs always give a byte-identical task.
- The random number generator used for generation is named explicitly in the world specification or generator code. A platform default or unseeded source is not allowed. The algorithm is implementer-defined.
- World execution is deterministic: the same state and the same call always give the same result and the same new state. Nothing in a world may depend on wall-clock time, thread scheduling or unordered collections.
- Each episode starts from a **fresh world instance** built from its task. World instances are never shared between episodes, because episodes run concurrently on virtual threads.
- Generation never uses the model.

---

## 5. Tools and Tool Execution

### 5.1 `SandboxEnv` responsibilities

Every world implementation, and the optional BFCL bridge (CT-3, EXP-8), provides the same capabilities. Method names are implementer-defined.

| Capability | Meaning |
|---|---|
| Initialize | Build the world from a task |
| Tool definitions | Return the tools as `ToolDef` / `ParamDef` records (names, parameters, types, required flags, enums) |
| Execute | Take a tool name and arguments and return a tool observation |
| State access | Return the current state and the initial state, for grading and for final-state diffs |

The BFCL bridge maps its `reset`, `step`, `state` and `evaluate` calls onto these capabilities.

### 5.2 Execution rules

- **A model mistake is never an exception.** An unknown tool name, a missing, mistyped or invalid argument, or a domain-rule violation returns an error observation with a world-defined error code (C2-D-4).
- Error observations count as **tool errors**. They are not parse failures and do not touch the consecutive-parse-failure counter (R6).
- An error observation is delivered to the model as a tool result, like any other.
- An exception inside world code is a software defect, not a model failure (§13).
- Tool names are matched exactly. Fuzzy matching never happens (Master Specification §10).

### 5.3 Tool observation content

| Information | Rule |
|---|---|
| Error flag | Success or error |
| Error code | World-defined. Present only on errors |
| Result content | Text or structured data for the model |

The wrapper text that turns an observation into a user message is a prompt component (§6.6).

---

## 6. Harness Mechanisms and Prompt Assembly

### 6.1 Tool-call protocol (frozen by the Master Specification)

All models use one JSON protocol inside ordinary chat messages. Model-specific native tool templates are never used.

- Call: `{"action": "call", "name": "<tool>", "arguments": {...}}`
- Final: `{"action": "final", "answer": "..."}`

### 6.2 Configurations

The five configurations, their three switches and their one-to-one correspondence are defined in CT-1 §8.1. Only the named switches change between configurations. Every other input (prompts, sampling, runtime, model) is identical.

| Switch | State A (default) | State B |
|---|---|---|
| Schema | Full multi-line JSON Schema block per tool | Compact one-line TypeScript-style signature per tool |
| Parser | Strict, no repairs | Limited, documented repairs (§6.4) |
| Decoding | Free generation, no constraint | Constrained generation (§6.5) |

### 6.3 Schema A/B (`SchemaRenderer`)

- State A renders each tool as a full multi-line JSON Schema block. State B renders each tool as one compact TypeScript-style signature.
- **Equivalence requirement:** parsing Schema B output back into `ToolDef` gives 100% identical tool names, parameter types, required flags and enums as the source `ToolDef`. `SchemaEquivalenceTest` proves it.
- The Schema B syntax definition shown to the model is the prompt component `schema_b_syntax` (CT-1 §8.2). The exact rendering is implementer-defined.

### 6.4 Parser A/B (`OutputParser`)

**What the parser decides (C2-D-4).** The parser turns raw reply text into one of three results: a **call** (tool name and arguments object), a **final** (answer text), or a **parse failure**. It checks JSON syntax and the shape of the two protocol forms. It does **not** check that the tool exists or that arguments are valid. Those checks belong to the world (§5.2).

| | State A | State B |
|---|---|---|
| Syntax | Strict JSON (`FAIL_ON_TRAILING_TOKENS`). No repairs | Strips a single outer code fence. Outside strings only, normalizes `True`/`False`/`None`. Lenient quotes and trailing commas |
| Types | No coercion | Lossless, schema-guided type coercion (e.g. `"5"` to `5` where the schema says integer) |
| Other | | Brace balancing is **OFF**. Fuzzy tool names are **never** used |

- The parser needs `ToolDef` only for State B coercion. For a tool name it does not know, no coercion is applied and the call passes to the world unchanged.
- Parsing never throws for bad model output. Bad output is a parse failure.
- The parser exposes, for every reply, both the raw text and (when parsing succeeds) the parsed action. Tab 3 needs the raw and repaired forms; where they are stored is CT-4 (§13).
- The Jackson 3 flags, the exact coercion list and the shape-validation details are implementer-defined and frozen by IC-1 (§11). `GoldenMalformed100Test` (10 fault categories × 10 cases) proves the behaviour.

### 6.5 Decoding A/B (`GrammarCompiler`, `GbnfEmitter`)

- **State A:** free generation. Constraint is `none`.
- **State B:** a flat union JSON Schema (`oneOf`: one branch per tool plus a `final` branch). The primary mechanism is `json_schema`. The fallback is a mechanically emitted GBNF grammar built from the same `ToolDef` records.
- A request never carries both a JSON Schema and a GBNF grammar (CT-3 rejects it with HTTP 400).
- `GrammarLiveTest` validates each model on 1,000 samples at temperature 0.8, requiring 100% valid output with a normal stop. A model that fails with `json_schema` uses the fallback.
- Truncation (`finish_reason = length`) is a format failure in **both** states (R5).
- The constraint is built from the world's tool definitions, independently of how Schema A/B renders them.

### 6.6 Prompt assembly (`PromptAssembler`)

- `PromptAssembler.build()` is the **sole** prompt builder for rollouts and probes.
- Inputs: the tool definitions, the conversation so far, the `MechanismConfig`, the prompt configuration (CT-1 §8) and the model's `supports_system_role` capability. Outputs: the post-fold messages and the constraint.
- **Role folding:** when `supports_system_role` is false, `RoleFoldAdapter` folds the system prompt into the first user message, separated by the `role_fold_separator` component. This is how Gemma-style templates are supported.
- **All** tool results and parse-error notices are sent as user messages, for every model.
- Every text that wraps a tool result or a parse-error notice, and every other text added by the harness, is a prompt component in `configs/prompts.yaml` and is covered by `prompts_sha256` (CT-1 §8.2, §8.3). Task text is task data, not a prompt component.
- The parse-error message is identical in State A and State B (R1).
- `supports_system_role` reaches Java in the `model_verify` job result (CT-3 §3.4). A template that folds the system text by itself, such as Gemma 3, counts as `true`, so `RoleFoldAdapter` does not fold it again.

### 6.7 Zero skew between rollouts and probes

- Probes build prompts, constraints and parses with the same classes, the same `MechanismConfig` and the same prompt configuration as rollouts.
- `PromptAssembler.build()` accepts a conversation history regardless of whether it came from a live episode or from a gold prefix. For the same history, rollouts and probes produce **byte-identical** output. `PromptParityTest` proves it.
- How probes use these classes (prefix selection, item scoring) is CT-4.

---

## 7. Oracle

### 7.1 Success definition (frozen by the Master Specification)

An episode succeeds if and only if all of these hold:

1. Every target field in the goal matches the final state.
2. No protected record was modified.
3. The episode terminated properly with a parsed final action (§8.4).

The text of the final answer is **not** graded. Success is a boolean. There is no partial credit.

### 7.2 Inputs

| Input | Provided by |
|---|---|
| Goal and protected records | The task |
| Initial state and final state | The world |
| Whether the episode terminated properly | `EpisodeRunner` |

### 7.3 Outputs

| Information | Used by |
|---|---|
| `success` | Episode outcome, analysis |
| Number of targets matched, and the total number of targets | Episode outcome, Tab 3 |
| Number of protected records modified | Episode outcome, Tab 3 |
| Oracle verdict on why it failed, if it did: `goal_unmet`, `side_effect` or none (§9) | `EpisodeRunner` |
| Final-state difference information | Tab 3 final-state diff (storage: CT-4) |

### 7.4 Rules

- `StateOracle` is invoked **once** per episode, when the episode ends, after any ending including abnormal ones. It still computes counts after an abnormal ending, and `success` is false.
- Matching of goal fields is deterministic, defined in each world specification, and covered by `OracleValidityTest`.
- What counts as a record, and what counts as modifying it, is defined in each world specification.
- The oracle never calls the model and never reads the final answer text.

### 7.5 Validity tests

Before any model runs, every world must pass these four automated tests via `hp generate --all --verify-oracle`:

| Test | Requirement |
|---|---|
| Gold-Pass | Replaying the gold trajectory succeeds on 100% of tasks |
| Random-Fail | A random-action baseline succeeds on 0% of tasks. The baseline is implementer-defined |
| Byte-Identical Determinism | Generating and running the same task twice gives byte-identical results |
| Side-Effect Detection | A deliberate change to a protected record is detected |

A failing world is not used for data collection (`WRL_ORACLE_TEST_FAILED`).

### 7.6 Human QA

The blind human QA workflow (240 episodes, 95% agreement) is defined by the Master Specification and CT-4. If QA agreement is below the threshold, the oracle is fixed and the affected runs are regenerated.

---

## 8. Agent Loop and Episode Lifecycle

### 8.1 Inputs and outputs

**Inputs:** task, `MechanismConfig`, model, sampling configuration (CT-1 §9), `replicate_id`, fresh world instance.
**Outputs:** the episode outcome (§8.7), assembled from loop results and the oracle verdict.

### 8.2 Counters

| Counter | Meaning |
|---|---|
| `steps_in_turn` | Model calls in the current user turn. Reset to 0 at the start of each user turn (R8) |
| `steps` | Model calls in the whole episode |
| `consecutive_parse_failures` | Parse failures in a row. Reset to 0 by any parsed reply (R3) |
| `format_errors` | Parse failures in the whole episode (including truncations) |
| `tool_errors` | Error observations returned by the world in the whole episode |

Limit values (frozen by the Master Specification): **8** model calls per user turn; **2** consecutive parse failures.

### 8.3 Loop

For each user turn (one, or two for two-turn tasks):

1. Append the user message for this turn to the history. Set `steps_in_turn = 0`.
2. Ask `PromptAssembler` for the messages and constraint.
3. Obtain a reply through the engine (CT-3, CT-4). If the model service reports that the prompt exceeds the slot's context, end the episode as `context_overflow` (§8.6). If infrastructure fails after retries, stop as in §8.6.
4. Increment `steps_in_turn` and `steps`.
5. Classify the reply:
   - If `finish_reason = length`, it is a parse failure, whatever the text contains (R5).
   - Otherwise, parse it with the configured parser (§6.4).
6. **Parse failure:** increment `format_errors` and `consecutive_parse_failures`. Append the raw reply to the history as the assistant message, then the fixed parse-error message as a user message (R1, R8). If `consecutive_parse_failures` is 2, end as `format_budget` (R2).
7. **Parsed call:** set `consecutive_parse_failures` to 0 (R3). Append the raw reply. Execute the call in the world. If the observation is an error, increment `tool_errors`. Append the observation as a user message (R6).
8. **Parsed final:** set `consecutive_parse_failures` to 0 (R3). Append the raw reply. If this is the last user turn, the episode ends normally with `terminated_properly = true` (R7). Otherwise, go to the next user turn at step 1.
9. If the episode has not ended and `steps_in_turn` equals 8, end as `step_limit` (C2-D-1). Otherwise return to step 2.

When the episode ends, for any reason, call `StateOracle` once (§7.4) and assemble the outcome.

The history always holds the **raw** model replies, never repaired text (R8).

### 8.4 Termination

| Ending | Trigger | `terminated_properly` | Loop-assigned `failure_reason` |
|---|---|---|---|
| Normal | Parsed final in the last user turn | `true` | None. The oracle decides (§9) |
| `format_budget` | 2 consecutive parse failures | `false` | `format_budget` |
| `step_limit` | 8 model calls in a user turn without ending | `false` | `step_limit` |
| `context_overflow` | The prompt exceeds the slot context | `false` | `context_overflow` |

An abnormal ending always has `success = false`.

### 8.5 Two-turn tasks

- `steps_in_turn` resets at the start of turn 2 (R8). `consecutive_parse_failures` is already 0, because a parsed final ended turn 1.
- A parsed final in turn 1 is **not** a proper termination (R7). The episode continues with the turn-2 user message.
- Any abnormal ending in turn 1 ends the episode and turn 2 is never played (C2-D-2).
- `StateOracle` runs once, at the end (R8).

### 8.6 Context overflow and infrastructure failures

- **Context overflow:** a prompt that exceeds the slot context ends the episode as `context_overflow`. It is scored as a model failure, because the conversation the model produced outgrew the context. CT-3 defines how the condition is reported. The mapping is derived (§12).
- **Infrastructure failure:** when a model call cannot be completed after the retry policy in CT-3, the episode is **not** scored and is not recorded as an episode outcome. The run is marked `FAILED_INFRA` (CT-5). Infrastructure failures are never recorded as a `failure_reason` and are never scored as model failures.

### 8.7 Episode outcome

The following information is produced for every completed episode. Storage layout, column names and types are CT-4.

| Information | Definition |
|---|---|
| `success`, `terminated_properly`, `failure_reason` | §7, §8.4, §9 |
| `targets_matched`, `side_effect_count` | From the oracle (§7.3) |
| `steps` | §8.2 |
| `format_errors`, `tool_errors` | §8.2 |
| Counts of replies by `finish_reason` (stop, length) | From the replies |
| Prompt tokens, completion tokens, cache hits, wall time | Accumulated from the replies (CT-3, CT-4) |
| `task_seed`, `tier`, `template_id` | §4.3, §4.4 |
| The full transcript: every message, raw replies, per-reply token counts and finish reasons | The history |
| Raw and parsed form of each reply; final-state difference | §6.4, §7.3 |

`steps_on_gold_prefix` appears in the Master Specification's episode columns without a definition. CT-4 §6.3 defines it.

### 8.8 Edge cases

| Situation | Result |
|---|---|
| Call 8 is garbled (the first parse failure in a row) | `step_limit`. No ninth call |
| Call 8 is a valid tool call | The call executes, then `step_limit` |
| Call 8 is a parsed final in the last turn | Normal ending, `terminated_properly = true` |
| Call 8 is the second consecutive parse failure | `format_budget` (§12, rule D1) |
| Reply parses as valid JSON but `finish_reason = length` | Parse failure (R5) |
| Reply cut because the slot context filled up (`finish_reason = length`) | Parse failure (R5), not `context_overflow`. Only a prompt that does not fit gives `context_overflow` |
| Unknown tool name | Tool error. The loop continues. No budget used |
| Fenced reply, State A | Parse failure |
| Fenced reply, State B | Parsed (outer fence stripped) |
| Tool error, then a good call | `consecutive_parse_failures` stays 0 throughout |
| Final in turn 1 of a two-turn task | Turn 2 starts. `terminated_properly` is still false |
| `step_limit` in turn 1 of a two-turn task | Episode ends. Turn 2 is not played |

---

## 9. Failure Reasons (closes CT-1 OD-1)

Exactly one primary reason is recorded for every failed episode. A successful episode has `failure_reason = null`.

| Value | Meaning | Set by |
|---|---|---|
| `format_budget` | Two consecutive parse failures | `EpisodeRunner` |
| `step_limit` | Eight model calls in one user turn without ending | `EpisodeRunner` |
| `context_overflow` | The prompt exceeded the slot context | `EpisodeRunner` |
| `goal_unmet` | The episode ended properly, but at least one goal target did not match | `StateOracle` verdict |
| `side_effect` | The episode ended properly and all targets matched, but a protected record was modified | `StateOracle` verdict |

**Precedence (C2-D-5)**

1. An abnormal ending (`format_budget`, `step_limit`, `context_overflow`) decides the reason. At most one can occur, because the episode stops at the first.
2. Otherwise, `goal_unmet` if any target did not match.
3. Otherwise, `side_effect` if any protected record was modified.
4. Otherwise, `null`.

The number of targets matched and the number of protected records modified are recorded separately for every episode, so no information is lost when two oracle conditions fail together.

Infrastructure failures are never a `failure_reason` (§8.6). CT-1 §5 holds the enum and has been updated with the two new values.

---

## 10. Validation and Error Handling

Model behaviour never raises an error. Everything a model can do wrong is an outcome (parse failure, tool error, or an episode ending). The conditions below concern the **authoring and verification** of worlds and mechanisms. They reuse the CT-1 conventions (§13 of CT-1) and exit-code classes: 2 for configuration, 4 for validation.

| Code | Raised when | Exit code |
|---|---|---|
| `CFG_SCHEMA_INVALID` (CT-1) | A world specification violates its schema or `schema_version` | 2 |
| `CFG_REFERENCE_UNRESOLVED` (CT-1) | A world refers to a missing tool, template or `slice_id` | 2 |
| `REC_CONFIG_ID_INVALID` (CT-1) | A `config_id` does not match its `MechanismConfig` | 4 |
| `WRL_ALLOCATION_INVALID` | Template, tier, split or task counts violate §4.4 | 4 |
| `WRL_TASK_OVERLAP` | A task appears in more than one split | 4 |
| `WRL_NONDETERMINISTIC` | Generating or running the same task twice gives different bytes | 4 |
| `WRL_ORACLE_TEST_FAILED` | A world fails any test in §7.5 | Per CT-5 |

Validation reports all failures in one pass and never repairs, defaults or coerces a value.

---

## 11. Implementer-Defined Items

These are deliberately **not** fixed by this contract. The named owner decides, documents the choice, and the stated test proves it. Reviewer approval is required before the due milestone.

| Item | Owner | Proved by | Due |
|---|---|---|---|
| World specification layout (field names, structure) | Each world owner | `CFG_SCHEMA_INVALID` checks | IC-1 (Week 4) |
| Goal and protected-record representation, and matching rules | Each world owner | `OracleValidityTest` | IC-1 |
| Gold trajectory (`GoldStep`) layout | Nikhil | Gold-Pass | IC-1 |
| Task generation algorithm and random number generator | Each world owner | Byte-Identical Determinism | IC-1 |
| Tier proportions across templates and the two-turn rounding rule | Each world owner | `WRL_ALLOCATION_INVALID` | IC-1 |
| Random-action baseline for Random-Fail | Nikhil | Random-Fail | IC-1 |
| Schema B syntax and exact rendering | Nikhil | `SchemaEquivalenceTest` | IC-1 |
| Jackson 3 parser flags, State B coercion list, shape-validation details (e.g. absent `arguments`, extra fields) | Nikhil | `GoldenMalformed100Test` | IC-1 |
| The 10 fault categories of `GoldenMalformed100Test` | Nikhil | The test itself | IC-1 |
| Canonical text of a call or final action, and the action equality rule (used for gold prefixes, the P5 target text, `matches_gold` and `steps_on_gold_prefix`) | Nikhil, reviewed by Namrata and Zeeshan | Shared fixtures | IC-1 |
| Wrapper templates for tool results and parse-error notices | Nikhil | `PromptParityTest`, `prompts_sha256` | Before Week 4 |
| Java record layouts and method signatures in `hp-contracts` | Nikhil, reviewed by Sachin | Compilation, ArchUnit | Week 3 |

---

## 12. Derived Rules (confirmed 2027-01-02)

These follow from the Master Specification, `ARCHITECTURE.md` or CT-1, without being stated there. Zeeshan confirmed all of them as written on 2027-01-02, for Nikhil.

| ID | Rule | Basis |
|---|---|---|
| D1 | Within one model call, the reply is handled first (parse, budget, execution, final), and the step limit is checked afterwards. A second consecutive parse failure on call 8 therefore ends as `format_budget`, not `step_limit`. | R2 is about the reply, R4 about the count. Needs an order, and the spec gives none |
| D2 | A prompt that exceeds the slot context is reported by the model service and ends the episode as `context_overflow`, scored as a model failure. | Master Specification §10 (R8 text) and `ARCHITECTURE.md` §4.2 (`CONTEXT_OVERFLOW`, never retried) |
| D3 | A tool call either applies completely or leaves the world state unchanged. A failed call never partly modifies state. | Needed for deterministic grading. Not stated in the spec |
| D4 | For one model, the same constraint kind (`json_schema` or GBNF) is used in every Decoding B rollout and probe. | Needed so Δ for decoding is not mixed across mechanisms. Not stated in the spec |
| D5 | The oracle is invoked once for every episode that ends through the loop, including abnormal endings. | R8 and the flowchart in `ARCHITECTURE.md` §8 |

---

## 13. Open Items (decided 2027-01-02)

Decided by Zeeshan, for every owner, without a teammate's review. Reasons are in [DECISIONS.md](../DECISIONS.md).

| ID | Open item | Blocks | Owner (with) | Decision (2027-01-02, Zeeshan) |
|---|---|---|---|---|
| CT2-OP-1 | How the model's `supports_system_role` capability reaches `PromptAssembler`. CT-1 does not store it, and it is read at model verification | Role folding for Gemma-style models, `PromptParityTest` | Zeeshan (Nikhil) | **Decided.** From the `model_verify` result, CT-3 §3.4 |
| CT2-OP-2 | Where the per-model constraint kind (D4) is recorded and carried into records | Collecting Decoding B data | Nikhil (Zeeshan, Sachin) | **Rule fixed, value in Week 6.** Recorded in the run manifest (CT-4 derived 6.7). `json_schema`, or GBNF for a model that fails `GrammarLiveTest` |
| CT2-OP-3 | S4 worlds: number of templates, allocation per template, tool inventories | Authoring S4 worlds (Weeks 9 to 16) | Zeeshan, Sachin (Nikhil) | **Decided.** 10 templates × 5 instances, tiers 3/4/3, 6 to 8 tools (§4.4) |
| CT2-OP-4 | Definition of `steps_on_gold_prefix` | The episode outcome (§8.7) | Nikhil (Zeeshan) | **Decided.** CT-4 derived 6.3 |
| CT2-OP-5 | Storage of the raw and parsed form of each reply, and of final-state differences (register blocker B6) | Tab 3 review and human QA | Nikhil (Namrata, Sachin) | **Decided.** `episode_turns`, CT-4 C4-D-3 |
| CT2-OP-7 | Complete list of prompt components (CT-1 OD-6) | Prompt freeze | Nikhil (Namrata) | **Decided.** The seven components in CT-1 §8.2 |

---

## 14. Acceptance Tests

| Test | Verifies | Blocked by |
|---|---|---|
| `CT2-T01 LoopRulesTest` | R1 to R8, C2-D-1 and C2-D-2: counters, resets, step limit on every call, call-8 cases, `format_budget`, two-turn behaviour, and every row of §8.8 | None |
| `CT2-T02 ParserBoundaryTest` | Unknown tool names and bad arguments give tool errors, never parse failures (C2-D-4). Both parse states leave `consecutive_parse_failures` untouched for tool errors | None |
| `CT2-T03 GoldenMalformed100Test` | State A and State B parser behaviour over 10 fault categories × 10 cases. Brace balancing is off. No fuzzy names | Fault category list (§11) |
| `CT2-T04 SchemaEquivalenceTest` | Schema B parses back into `ToolDef` with identical names, types, required flags and enums | Schema B syntax (§11) |
| `CT2-T05 GrammarLiveTest` | Per model, 1,000 samples at temperature 0.8, 100% valid with a normal stop | Week-6 benchmark |
| `CT2-T06 PromptParityTest` | Rollouts and probes produce byte-identical messages and constraints for the same history | None |
| `CT2-T07 OracleValidityTest` | Gold-Pass, Random-Fail, Byte-Identical Determinism and Side-Effect Detection for every world (§7.5) | World specifications |
| `CT2-T08 FailureReasonTest` | The five values and the precedence in §9, including `null` on success and no value for infrastructure failure | None |
| `CT2-T09 TaskNumberingTest` | `task_index`, `task_id`, `template_id` and `tier` follow §4.4. The first 30 `eval` tasks cover all ten templates | None |
| `CT2-T10 AllocationTest` | Counts per template and split, tier rules, 30% two-turn share, at least 25 probe tasks with 3 or more gold steps, no overlap between splits | World specifications |
| `CT2-T11 IsolationTest` | Concurrent episodes never share a world instance. Resetting reproduces the initial state | None |
| `CT2-T12 MockProofTest` | The Week-6 mock-model proofs in Master Specification §16.1 (Mock 1 and Mock 2), using `ScriptedInferenceStub` | CT-3 stub |

CT-2 is accepted when every test not blocked passes on Ubuntu and Windows CI, and every blocked test has been unblocked and passes.

---

## 15. Change Control

Changes follow CT-1 §16. In addition:

- Changing a frozen decision (C2-D-1 to C2-D-6) requires a written change request, review by a second team member and approval by Zeeshan.
- Changing the loop rules, parser behaviour, the oracle success definition or the failure reason set after data collection starts is a **breaking** change. Data collected under the old behaviour must not be merged with data collected under the new one.
- Closing an open item (§13) or confirming a derived rule (§12) is a compatible change.
