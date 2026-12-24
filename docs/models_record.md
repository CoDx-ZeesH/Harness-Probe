# Candidate Models Record (R0-Z8)

**Date:** 2026-12-24. **Run by:** Zeeshan. **Status:** candidate list committed in [configs/models.yaml](../configs/models.yaml). The Week-6 benchmark (R3-Z1) narrows it, and the 6 + 2 roster is locked in Week 9 (R4-Z1).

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

All ten fit in 6 GB by this estimate, the largest at about 3.0 GB. The estimate leaves out llama.cpp's compute buffers, which grow with model size, so the Week-6 benchmark must measure each model (open item 17). The Gemma 3 KV figure is an upper bound, because Gemma 3 uses a sliding window on most layers.

## What the checks found

1. **A bug in R2-Z2, fixed.** SmolLM3's chat template uses `{% generation %}`, a Hugging Face tag that marks assistant text for training. `supports_system_role` failed on it. The tag is now rendered as plain text, as Hugging Face `transformers` does, and a test covers it.
2. **Gemma 3 folds the system text itself.** Its template puts the system text at the start of the first user message, joined by a blank line. The check reports `supports_system_role = true`, so Java's `RoleFoldAdapter` would not fold, and the separator is the template's `\n\n`, not `role_fold_separator`. See open item 16.
3. **Four candidates think by default.** Qwen3 0.6 B, 1.7 B and 4 B, and SmolLM3, write a reasoning section before the answer unless thinking is turned off. The service keeps that text in the reply (`reasoning_format: none`, R0-Z6), so `OutputParser` would see it. CT-3 has no request field to turn thinking off. See open item 20.
4. **SmolLM3 puts the date in every prompt.** Its template adds "Today Date: …" to the system message, so the same messages build a different prompt on a different day. See open item 21.

## How to repeat the checks

The script used is not committed. To repeat a check for one model, download its file into the `models_dir` of `configs/local.yaml` and run the `model_verify` job (R2-Z1) with the `sha256` from `models.yaml`. That job runs the SHA-256 check, the header reader, the system-role check and the VRAM estimate on the full file.
