# hp_llmops Record (R2-Z2)

**Date:** 2026-12-21. **Run by:** Zeeshan. **Status:** built and tested. The VRAM overhead and its tolerance are provisional until the Week-6 benchmark (R3-Z1).

`hp_llmops` checks a model before it is used. The `model_verify` and `model_smoke` jobs (R2-Z1) will call it. Its parts follow Implementation plan A9 and the `model_verify` result in CT-3 §3.4.

| Part | File | What it does |
|---|---|---|
| GGUF reader | `gguf.py` | Reads `n_layers`, `n_kv_heads`, `head_dim`, `n_ctx_train` and the chat template from the file header, without loading the weights |
| SHA-256 check | `sha.py` | Compares the file's SHA-256 with the registry and raises `MODEL_HASH_MISMATCH` (CT-1 §13) when they differ |
| System-role check | `system_role.py` | Decides `supports_system_role` from the chat template (CT-3 derived rule 6.8) |
| VRAM estimate | `vram.py` | Model file size + KV cache + overhead, the plan's formula |
| Readiness smoke | `smoke.py` | Three checks on the running server, through `llama_client`, the only client of `llama-server` |

## How each part works

**GGUF reader.** It reads GGUF versions 2 and 3. Some details are not always stated in the header:

- **Head size:** if it isn't stated, it is the embedding size ÷ the number of heads.
- **KV heads:** if they aren't stated, they equal the number of heads.
- **KV heads per layer:** some models vary them by layer. The reader keeps every layer's value, and `n_kv_heads` is the largest.

The vocabulary arrays are skipped, so the reader takes about 0.3 s on a 469 MiB file. A file it cannot read, or one missing a required value, raises an error. It never guesses a value.

**System-role check.** The template is rendered twice in a sandbox, first with only a user message, then with a system message added. The system role is supported when the second render succeeds and contains the system text. llama.cpp uses the same test for its own `supports_system_role`, and both agree on the test model.

- A template that raises an error on a system message (Gemma-style) gives `false`.
- A template that silently drops the system message gives `false`.
- A template that folds the system text into the user turn itself gives `true`, because the text is kept.
- A template that fails even without a system message is reported as an error.
- The Hugging Face tag `{% generation %}...{% endgeneration %}` (used by SmolLM3) is rendered as plain text, as `transformers` does. Added 2026-12-24 after R0-Z8 found it.

**VRAM estimate.**

- **KV cache:** for each layer on the GPU, KV heads × (key size × key-type bytes + value size × value-type bytes) × `ctx_per_slot` × `slots`. With equal sizes and types this is the plan's 2 × layers × KV heads × head size × `ctx_per_slot` × slots × bytes.
- **Partial offload:** with `gpu_layers` below the layer count, the weights and the KV cache are scaled to the layers on the GPU.
- **Limitation:** models with sliding-window layers need less KV cache, so the estimate is too high for them.

**Readiness smoke.** It runs three checks and stops at the first failure:

1. `llama-server` reports ready.
2. Its `slots` and `ctx_per_slot` match the profile.
3. One short reply (8 tokens at most) finishes normally.

## Measurements

Setup: `laptop_6gb`, Qwen2.5-0.5B Q4_K_M (469 MiB file), build `b13368`, `--no-cache-prompt`. "Measured" is the GPU memory in use after one short reply, from `nvidia-smi`.

| Slots × context | Cache type | Measured | Estimate | Difference |
|---|---|---|---|---|
| 2 × 4096 | q8_0 | 563 MiB | 563 MiB | 0 |
| 1 × 4096 | q8_0 | 537 MiB | 537 MiB | 0 |
| 2 × 4096 | f16 | 599 MiB | 608 MiB | +9 |
| 2 × 8192 | q8_0 | 619 MiB | 614 MiB | −5 |

- **KV cache:** for 2 × 4096 with `q8_0`, `llama-server` reported 51.00 MiB, the exact value of the formula.
- **Overhead:** the remaining 43 MiB is the provisional overhead. The rows match closely because they use the same model the overhead was measured on.
- **Weights:** the server kept 89 MiB of this model's weights (the token embeddings) in normal memory, so "file size" is not exactly what lands on the GPU. The overhead absorbs this difference for this model, but not necessarily for others.

**Week 6** must measure every candidate model, set the overhead and record the tolerance (plan A9 acceptance). The rule was fixed on 2027-01-02: the overhead is the largest measured gap between real use and the estimate, and a model fits if the total is at most 90% of the card's memory.

## Run the tests

- `tests/test_llmops.py`: 19 tests, no GPU needed. They use small GGUF files written by `tests/gguf_writer.py`, and the fake server for the smoke.
- `tests/test_real_server.py`: the same checks against the real model and server. The reader, the SHA-256 and the system-role answer agree with `llama-server`, and the smoke passes.

Dependency added: `jinja2==3.1.6` (BSD licence), used to render chat templates.
