# Candidate Models Record (R0-Z8)

**Date:** 2026-12-24. **Run by:** Zeeshan. **Status:** candidate list committed in [configs/models.yaml](../configs/models.yaml). The Week-6 benchmark (R3-Z1) checks it, and the 6 + 2 roster is locked in Week 9 (R4-Z1). **Changed on 2027-01-02:** four models were removed and two added, see "Changes on 2027-01-02".

## How the list was chosen

- **Generation:** Zeeshan chose the newer model generation: Qwen3, Llama 3.2, Gemma 3, SmolLM3 and Phi-4-mini.
- **Lineages:** all five lineages of CT-1 §5, so the roster can meet the rule of at least 4.
- **Sizes:** 0.6 B to 4 B. Three models are at most 1 B: `qwen3_0_6b`, `llama3_2_1b` and `gemma3_1b`. P5 needs a model of that size (R0-Z7).
- **Quantization:** every file is Q4_K_M, so models differ by family and size, not by quantization.
- **Sources:** each file comes from a public, non-gated Hugging Face repository, listed at the top of `models.yaml`. Official repositories were used where they offer Q4_K_M (Qwen, ggml-org); otherwise unsloth or bartowski. The SHA-256 pins the exact file whatever its source.
- **SHA-256:** the value Hugging Face publishes for each file (its LFS object id), which is the SHA-256 of the whole file. The files were not downloaded. `hp_llmops` checks every file again on each machine (`MODEL_HASH_MISMATCH`).
- **`param_b`:** the size in the model's published name. For example, Llama 3.2 1B has about 1.24 B parameters but is recorded as 1.

## Checks on each file

The first 16–32 MiB of each file (the GGUF header) were downloaded with an HTTP range request and read with `hp_llmops`. Nothing was kept on disk. The VRAM estimate uses the `laptop_6gb` profile: 2 slots × 4,096 context, q8_0 KV cache, all layers on the GPU, and the provisional 43 MiB overhead.

| `model_id` | Architecture | Layers | KV heads × head size | Trained context | File (MiB) | VRAM estimate (MiB) | System role | Thinks by default |
|---|---|---|---|---|---|---|---|---|
| `qwen3_0_6b` | qwen3 | 28 | 8 × 128 | 40,960 | 378 | 897 | Yes | Yes |
| `qwen3_1_7b` | qwen3 | 28 | 8 × 128 | 40,960 | 1,223 | 1,742 | Yes | Yes |
| `qwen3_4b` | qwen3 | 36 | 8 × 128 | 40,960 | 2,382 | 3,037 | Yes | Yes |
| `qwen3_4b_instruct_2507` | qwen3 | 36 | 8 × 128 | 262,144 | 2,382 | 3,037 | Yes | No |
| `llama3_2_1b` | llama | 16 | 8 × 64 | 131,072 | 770 | 949 | Yes | No |
| `llama3_2_3b` | llama | 28 | 8 × 128 | 131,072 | 1,926 | 2,445 | Yes | No |
| `gemma3_1b` | gemma3 | 26 | 1 × 256 | 32,768 | 769 | 922 | Yes, folded by the template | No |
| `gemma3_4b` | gemma3 | 34 | 4 × 256 | 131,072 | 2,374 | 2,995 | Yes, folded by the template | No |
| `smollm3_3b` | smollm3 | 36 | 4 × 128 | 65,536 | 1,827 | 2,176 | Yes | Yes |
| `phi4_mini` | phi3 | 32 | 8 × 128 | 131,072 | 2,376 | 2,963 | Yes | No |

All ten fit in 6 GB by this estimate, the largest at about 3.0 GB. The estimate leaves out llama.cpp's compute buffers, which grow with model size, so the Week-6 benchmark must measure each model (rule in [DECISIONS.md](DECISIONS.md)). The Gemma 3 KV figure is an upper bound, because Gemma 3 uses a sliding window on most layers.

## What the checks found

1. **A bug in R2-Z2, fixed.** SmolLM3's chat template uses `{% generation %}`, a Hugging Face tag that marks assistant text for training. `supports_system_role` failed on it. The tag is now rendered as plain text, as Hugging Face `transformers` does, and a test covers it.
2. **Gemma 3 folds the system text itself.** Its template puts the system text at the start of the first user message, joined by a blank line. The check reports `supports_system_role = true`, so Java's `RoleFoldAdapter` would not fold, and the separator is the template's `\n\n`, not `role_fold_separator`. Accepted on 2027-01-02.
3. **Four candidates think by default.** Qwen3 0.6 B, 1.7 B and 4 B, and SmolLM3, write a reasoning section before the answer unless thinking is turned off. The service keeps that text in the reply (`reasoning_format: none`, R0-Z6), so `OutputParser` would see it. CT-3 has no request field to turn thinking off. Those four were removed on 2027-01-02.
4. **SmolLM3 puts the date in every prompt.** Its template adds "Today Date: …" to the system message, so the same messages build a different prompt on a different day. **Correction (2027-01-02): both Llama 3.2 models do the same**, which this check had missed.

## Changes on 2027-01-02

Tested on build `b13368` with `--no-cache-prompt --min-p 0`. Qwen3 0.6B was downloaded (its SHA-256 matched `models.yaml`) and run. For the other models the real chat template was taken from the file header and rendered by `llama-server` through `/apply-template`, with Qwen3 0.6B as the loaded model. Qwen3 1.7B, Qwen3 4B, Gemma 3 4B and the two new models were not rendered this way.

**Today's date in the prompt**

| Template | Default | With `--chat-template-kwargs {"date_string":"26 Jul 2024"}` |
|---|---|---|
| `llama3_2_1b`, `llama3_2_3b` | `Today Date: 02 Jan 2027` | `Today Date: 26 Jul 2024`, always |
| `smollm3_3b` | `Today Date: 02 January 2027` | Unchanged. The template has no override |
| `qwen3_4b_instruct_2507`, `gemma3_1b`, `phi4_mini` | No date | Same prompt as without it |

Every launch now uses this argument (CT-1 §12.4).

**Thinking, on Qwen3 0.6B**

| Setting | Free reply | Reply with `json_schema` |
|---|---|---|
| Default | Thinks. Cut at 300 tokens before it answered | No thinking, valid JSON |
| `--reasoning off`, or `enable_thinking: false` | Starts with an empty `<think></think>` block | **HTTP 400**: "Unexpected empty grammar stack after accepting piece: <think>" |

With thinking on, only the unconstrained arm of the Decoding comparison thinks. With thinking off, the constrained arm cannot run. So `qwen3_0_6b`, `qwen3_1_7b`, `qwen3_4b` and `smollm3_3b` were removed. Only Qwen3 0.6B was run; the other three were removed because their templates work the same way.

**Added:** two non-thinking models, so that six primary and two reserve models remain. Only the headers were read, with the same checks as above. Neither template has a date or a thinking section.

| `model_id` | Architecture | Layers | KV heads × head size | Trained context | File (MiB) | VRAM estimate (MiB) | System role | Thinks by default |
|---|---|---|---|---|---|---|---|---|
| `smollm2_1_7b` | llama | 24 | 32 × 64 | 8,192 | 1,007 | 1,866 | Yes | No |
| `qwen2_5_1_5b` | qwen2 | 28 | 2 × 128 | 32,768 | 1,066 | 1,228 | Yes | No |

Both are one generation older than the original choice.

**Provisional roster.** Primary: `qwen3_4b_instruct_2507`, `llama3_2_1b`, `llama3_2_3b`, `gemma3_1b`, `gemma3_4b`, `phi4_mini`. Reserve: `smollm2_1_7b`, `qwen2_5_1_5b`.

## How to repeat the checks

The script used is not committed. To repeat a check for one model, download its file into the `models_dir` of `configs/local.yaml` and run the `model_verify` job (R2-Z1) with the `sha256` from `models.yaml`. That job runs the SHA-256 check, the header reader, the system-role check and the VRAM estimate on the full file.
