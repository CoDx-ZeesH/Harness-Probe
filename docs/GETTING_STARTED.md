# Getting Started with Harness-Probe

Welcome. This page tells you which document to open, what you own, and how to start coding. It does not repeat the details. Those live in the documents below.

---

## 1. The documents

| Document | What it is | Open it when you want to know… |
|---|---|---|
| **Master Implementation Specification** (PDF) | The research plan: the question, experiments, statistics, 40-week roadmap | *Why* we build something and *what* the project must achieve |
| `ARCHITECTURE.md` | The system shape: three processes, modules, packages, tech stack | *Where* a piece of code lives and how the processes talk |
| `DATA_CONTRACT_REGISTER.md` | The index of the five contracts: owners, dependencies, priorities | *Which* contract covers a topic and *who* owns it |
| `CT-1_SHARED_CONFIGURATION_AND_IDENTIFIERS.md` | IDs, enums, provenance, hashes, config files | The exact name, format or allowed value of anything shared |
| `CT-2_CORE_EXECUTION.md` | Worlds, tools, mechanisms (Schema/Parser/Decoding), agent loop, oracle | How an episode runs and how it is graded |
| `CT-3_JAVA_PYTHON_AND_MODEL_INFERENCE_APIS.md` | Java ↔ Python HTTP API, `llama-server`, errors, retries | What a request and response look like |
| `CT-4_PROBE_AND_EXPERIMENT_DATA.md` | Probe and episode records, storage, cache, Parquet, merge, freeze | What gets saved, and how |
| `CT-5_RESULTS_AND_PANEL_INTERFACES.md` | Run states and events, analysis tables, predictor, CLI exit codes | What the Panel and CLI receive |
| `IMPLEMENTATION_MASTER_PLAN.md` | The team roadmap: phases, tasks, owners, handoffs, checkpoints | *When* something is due and *who waits for it* |
| `IMPLEMENTATION_SACHIN.md`, `IMPLEMENTATION_NIKHIL.md`, `IMPLEMENTATION_ZEESHAN.md`, `IMPLEMENTATION_NAMRATA.md` | One plan per person: components, steps, tests, deadlines | *How* to build your own part |

## 2. How the documents fit together

Think of a house:

- The **Specification** is the client's brief: what the house is for.
- **Architecture** is the floor plan: which rooms exist and where.
- The **Contracts** are the plumbing and wiring standards: every pipe that crosses between rooms must match them exactly.
- The **Implementation Plans** are the build schedule: who builds which room, in what order.

**If two documents disagree:** contracts win for interfaces, then the Specification, then Architecture (see the register, section 1). Don't choose for yourself. Raise it with the team.

## 3. Where to look

| Question | Look in |
|---|---|
| What must this feature do? | Your individual plan, then the contract section it cites |
| What exact field, ID or error code do I use? | The contract (CT-1 for shared names) |
| Who gives me the input I need, and when? | Master plan §4.1 (handoffs) and your plan's "Handoffs" section |
| Who owns this component? | Master plan §3, or the register §5 |
| Is this decided, or still open? | `DECISIONS.md`. It also lists what still needs a measurement |
| What test proves my work is done? | Your plan's "Test checklist", and the contract's acceptance tests (named like `CT2-T01`) |
| What is due this week? | Master plan §5 (phases R0–R7) and your plan's "Implementation sequence" |

## 4. How to start a task

1. **Find your task** in your plan (task IDs look like `R2-S3`).
2. **Read the contract sections** it cites. Nothing more is needed.
3. **Check dependencies.** Is the input you need ready? If not, use the stand-in listed for it (for example `ScriptedInferenceStub`, `MockLlamaServer`, or synthetic Parquet in `contracts/fixtures/ct4/`).
4. **Write the tests first** where a contract names them, so you know what "done" means.
5. **Build** only what the contract and your plan describe.
6. **Run CI locally**, then open a pull request. A second team member reviews it. Review is mandatory for `contracts/`, `hp-mech` and `hp-worlds`. While no teammate can review, the rule in CT-1 §16.2 applies.
7. **Integrate** at the checkpoint named in your plan (IC-0, IC-1, W6 Core Gate, IC-2 and so on).
8. **Mark it done** only when it meets the definition of done in master plan §13.

**Example.** Namrata starts `ProbeEngine` (task `R2-M2`). Her plan points to CT-4 §4.1. She needs Nikhil's `PromptAssembler` (handoff H8, Week 5). Until then she codes against the CT-2 records with a stub. Her tests are `CT4-T03` and `CT4-T04`.

## 5. Who owns what

| Person | Main areas |
|---|---|
| **Sachin** | Repository and CI, `hp-contracts` (CT-1 types), `RunService`, `RolloutBatchRunner`, cache, DuckDB/Parquet storage, Java client and process supervisors, CLI (`validate`, `merge`, `freeze`), experiment files, Smart-Home world |
| **Nikhil** | `hp-mech` (prompts, Schema/Parser/Decoding), `EpisodeRunner`, world framework, `TaskGenerator`, `StateOracle`, Files and Calendar worlds, `prompts.yaml` |
| **Zeeshan** | Python service (`hp_inference`), `llama-server` client, LLMOps (`hp_llmops`), statistics and predictors (`hp_analysis`), model registry and benchmarks, Hospital world; approves cross-component decisions |
| **Namrata** | Control Panel (Tabs 1–6), `RunEventBus`, `ProbeEngine`, `PrefixExtractor`, `CostRatioTracker`, QA rating workflow, Inventory and Ledger worlds |

Full table: master plan §3.

## 6. Rules everyone follows

- **Follow the contracts exactly.** Use their names, fields and codes. Don't add your own.
- **Never change a shared interface on your own.** After Week 3, any contract change needs a written change request, a review, and Zeeshan's approval.
- **Stay inside your component.** Java never calls `llama-server`. Python never calls Java. Statistics run only in Python. Python reads only Parquet.
- **Check dependencies before you start**, and tell the receiver as soon as your handoff is ready.
- **Don't guess.** If something is unclear or marked open, ask the owner named in the contract.
- **Never use mock data or test doubles in real data collection.**

## 7. Words you will see

| Term | Meaning |
|---|---|
| **Harness** | The code around a model that builds prompts and reads its replies |
| **Mechanism / switch** | One of three harness parts we test: Schema, Parser, Decoding |
| **State A / B** | The two settings of a switch (A = default, B = alternative) |
| **`config_id`** | The name of a full setting: `H0` (all A), `schema_B`, `parser_B`, `decoding_B`, `inter_PB_DB` |
| **World** | A small simulated environment with tools (Files, Calendar, …). S4 worlds are only for external testing |
| **Task / episode** | A task is a job in a world; an episode is one model attempt at it |
| **Oracle** | The code that decides whether an episode succeeded |
| **Probe** | A cheap single-turn test (families P1–P6) |
| **Unit** | One model × one world × one mechanism (72 core units) |
| **Δ (delta)** | Success with B minus success with A for a unit |
| **ρ (rho)** | Probe token cost divided by rollout token cost (target ≤ 0.20) |
| **Provenance** | The 15 columns on every record that say how it was produced |
| **IC-0 … IC-4** | Integration checkpoints where everyone's parts must work together |
| **Derived rule** | A rule worked out from the documents that its owner must confirm by Week 3 |

---

**Your first step:** open your own `IMPLEMENTATION_<name>.md` and read sections 0, 1 and the implementation sequence.
