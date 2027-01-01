# Week-2 Smoke Record: Real `llama-server` (R0-Z6)

**Date:** 2026-12-21. **Run by:** Zeeshan. **Status:** measured. All seven decisions were taken on 2027-01-02 by Zeeshan ([DECISIONS.md](DECISIONS.md)).

This file records how the chosen `llama.cpp` build really behaves. It is evidence, not a contract. Contract changes it suggests are listed under "Decisions needed".

## Result

The Python service works with a real `llama-server`. CT3-T06, T07, T08, T09 and T13 pass with the limits stated below.

Two points needed a decision before data is collected:

1. **The same seed does not always give the same reply** with the server's default settings. Adding `--no-cache-prompt` fixes it for calls made one at a time. Parallel calls can still differ.
2. **Four launch settings cannot be verified at attach**, because the server does not report them.

## Setup

| Item | Value |
|---|---|
| Build | `b13368`, the build that `llama.cpp` marks as its stable release `v1.2.0` (same commit, `7b923e60a`) |
| Server archive | `llama-b13368-bin-win-cuda-12.4-x64.zip`, SHA-256 `3295675782a69300436556f588fc56c3bd09200c6c9a259aca1114c0bcd56654` |
| CUDA runtime archive | `cudart-llama-bin-win-cuda-12.4-x64.zip`, SHA-256 `8c79a9b226de4b3cacfd1f83d24f962d0773be79f1e7b75c6af4ded7e32ae1d6` |
| Model | `qwen2.5-0.5b-instruct-q4_k_m.gguf`, SHA-256 `74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db`. Test model only, not a roster choice |
| Machine | Windows 11, RTX 3050 Laptop 6 GB, driver 617.71 |
| Profiles | `laptop_6gb`; also `cpu_smoke` with the same binary |

Launch command for `laptop_6gb`:

```text
llama-server --model <absolute path> --host 127.0.0.1 --port 8081 --parallel 2 --ctx-size 8192
  --cache-type-k q8_0 --cache-type-v q8_0 --flash-attn on --gpu-layers all --no-cache-prompt
```

- `--ctx-size` is the total over all slots: `slots × ctx_per_slot`.
- Use an absolute model path. The server reports the path exactly as given, and attach compares it.
- `--no-cache-prompt` was a proposal here (decision 1). Every launch now uses it, with `--min-p 0` and a fixed date (CT-1 §12.4).

**Not covered:** Java's `LlamaServerManager` (the server was started by hand and by the tests), Ubuntu, Colab, and any other model.

## Version lock

`llama-server --version` prints to **stderr**, not stdout:

```text
version: 1.2.0-dev (build 13368, commit 7b923e60a)
built with Clang 22.1.8 for Windows x86_64
```

The second line names the compiler and platform, so `version_string` holds the first line only. Over HTTP the server reports `b13368-7b923e60a`. Attach checks the build number and commit; the `1.2.0-dev` part is not available over HTTP.

## Upstream operations

| Purpose | Path | Notes |
|---|---|---|
| Readiness | `GET /health` | 503 while loading, then 200 |
| Properties | `GET /props` | See the next section |
| Slot status | `GET /slots` | `is_processing` per slot |
| Generation | `POST /v1/chat/completions` | Streaming, with `stream_options.include_usage` |
| Tokenisation | `POST /tokenize` | `with_pieces: true` returns the text of each token |

| Our field | Upstream field |
|---|---|
| `constraint.json_schema` | `json_schema` |
| `constraint.gbnf` | `grammar` |
| `temperature`, `top_p`, `top_k`, `seed`, `max_tokens` | Same names |

Python also sends `reasoning_format: none` (see "Thinking text").

## Launch settings at attach (CT3-OP-2)

| Setting | Readable? | Source |
|---|---|---|
| Build and commit | Yes | `build_info` |
| Model path | Yes | `model_path` |
| `slots` | Yes | `total_slots` |
| `ctx_per_slot` | Yes | `default_generation_settings.n_ctx` |
| `cache_type_k`, `cache_type_v`, `flash_attn`, `gpu_layers` | **No** | Listed in `unverified_settings` |

CT3-T06 asks that a mismatch in *each* launch setting gives `ATTACH_MISMATCH`. That is not possible for the last four. Java starts the server with these values, so its declared values are recorded.

## Context limit (CT3-OP-3)

- The limit counts **prompt tokens only**. `max_tokens` plays no part in accepting the request.
- The largest accepted prompt is `ctx_per_slot − 1` tokens: 4,095 of 4,096 was accepted and 4,096 was rejected. CT-3 §3.3 says a prompt that *exceeds* the limit is rejected, so the real limit is one token lower.
- A longer prompt gives HTTP 400 with type `exceed_context_size_error`, which becomes `CONTEXT_OVERFLOW`.
- If the context fills up during the reply, `finish_reason` is `length`, the same as reaching `max_tokens`. It can be recognised because `prompt_tokens + completion_tokens` equals `ctx_per_slot`.

## Sampling (CT3-T13)

**`top_k = 0` disables top-k.** With `top_k = 40`, 40 candidate tokens were left. With `top_k = 0`, at least 2,000 were left, which was the most we asked for. Both used `min_p = 0`.

**The server applies `min_p = 0.05` by default**, and `sampling.yaml` does not mention it. With `top_k = 0` and temperature 1.0, it left 37 candidates. At temperature 0 it made no difference, as expected. It matters for tests at temperature 0.8, such as `GrammarLiveTest`.

## Same seed, same reply

Each number is how many different replies one request produced, for three prompts. `1` means always the same. Each prompt ran 12 times one at a time. With two slots, it then ran 12 more times in parallel, and the parallel column counts both sets together. Replies had up to 200 tokens.

| Slots | Prompt cache | Cache type | Temp. | One at a time | With parallel calls |
|---|---|---|---|---|---|
| 2 | on (default) | q8_0 | 0.0 | 2, 2, 2 | 8, 6, 5 |
| 2 | on (default) | q8_0 | 0.8 | 2, 2, 1 | 8, 5, 8 |
| 2 | off | q8_0 | 0.0 | **1, 1, 1** | 2, 2, 3 |
| 2 | off | q8_0 | 0.8 | **1, 1, 1** | 2, 2, 2 |
| 1 | on (default) | q8_0 | 0.0 | 2, 2, 2 | – |
| 1 | off | q8_0 | 0.0 | **1, 1, 1** | – |
| 2 | off | f16 | 0.0 | **1, 1, 1** | 2, 2, 1 |

"Off" means `--no-cache-prompt`. The one-slot and f16 rows also had `--cache-ram 0`; with two slots and q8_0, adding it did not change the one-at-a-time result.

- **Prompt cache:** the server reuses work from earlier prompts. This changes the reply slightly, so a result depends on what ran before it.
- **Parallel calls:** two requests computed together can also change each other's replies. This remains with the cache off. CT-1 §9 already expects this kind of variation, and EXP-6 measures it.

**Cost of turning the cache off:** a repeated 3,030-token prompt took about 264 ms to process instead of 8 ms. Larger models will take longer, and multi-turn episodes pay this on every turn.

## Constraints

| Input | Result |
|---|---|
| Valid schema or grammar | Enforced |
| Invalid schema or grammar | HTTP 400, becomes `CONSTRAINT_REJECTED` |
| **Empty grammar (`""`)** | **Silently ignored: the reply is unconstrained** |

Python now rejects an empty `gbnf` with `BAD_REQUEST`, so a constraint can never disappear unnoticed. `inference.yaml` shows this as `minLength: 1`.

## Thinking text

When a model's chat template uses `<think>` blocks, the server removes that text from the reply and returns it in a separate field. CT-3 requires the raw reply unchanged, so Python now sends `reasoning_format: none`, which keeps it in place. This was tested with a custom template and a forced reply, not with a real thinking model.

## Other behaviour

- Closing the connection stops generation. The slot was free after about 16 ms.
- The server queues extra requests itself instead of refusing them, so `BUSY` has to come from Python's own count.
- `--help` says special tokens inside user messages are interpreted by default (`--chat-input-special`). Text such as `<|im_end|>` in a message could then act as a control token. Not tested.
- `/props` reports `chat_template_caps.supports_system_role`, which may help `model_verify`.

## Decisions (taken 2027-01-02)

Recommendations 1, 2, 3, 4, 6 and 7 were accepted as written. For 5, a cut reply stays a format failure (`length`, R5).

| # | Decision | Recommendation | Who | Before |
|---|---|---|---|---|
| 1 | Turn the prompt cache off? | Yes, add `--no-cache-prompt` to every launch, so a result does not depend on earlier requests. The flag is not part of `server_fingerprint` or `comparability_key`, so it must be fixed for all runs | Zeeshan, Sachin | Any data collection |
| 2 | Accept variation from parallel slots? | Yes, and let EXP-6 measure it. One slot is the alternative, but slower. CT-1 §7.2 says `slots` does not change what the model computes; the table above shows that replies can change | All | Any data collection |
| 3 | Turn off the default `min_p`? | Yes, launch with `--min-p 0`, so that only `sampling.yaml` controls sampling | Zeeshan, Sachin | `GrammarLiveTest` |
| 4 | Accept four unverifiable settings? | Yes, and correct the CT3-T06 wording | Zeeshan, Sachin | Week-3 freeze |
| 5 | How to score a reply cut off by the context limit? | Choose between a format failure (`length`, as now) and `context_overflow` | Nikhil, Zeeshan | Week-3 freeze |
| 6 | Pin `b13368`? | Yes, if `P5ScoringTest` also passes on it | All | Any data collection |
| 7 | Extra `llama_cpp.lock` fields (CT-1 OD-5)? | None needed. Archive checksums are in this file | Zeeshan, Sachin | Week-3 freeze |

## Run the tests again

The tests are in [test_real_server.py](../python/tests/test_real_server.py). They are skipped unless both variables are set. From `python/`, in PowerShell:

```powershell
$env:HP_REAL_LLAMA_SERVER = "<path to llama-server.exe>"
$env:HP_REAL_MODEL = "<path to the GGUF file>"
uv run pytest tests/test_real_server.py
```

Set `HP_REAL_CPU=1` to use the `cpu_smoke` settings.

| Run | Result |
|---|---|
| `laptop_6gb` on the GPU | 10 passed, four runs in a row |
| `cpu_smoke` | 9 passed, 1 skipped (the parallel-slot test needs two slots) |
