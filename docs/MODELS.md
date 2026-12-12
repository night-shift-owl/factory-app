# Agent models

All models are called through LiteLLM (`http://litellm:4000`), never directly. Paperclip shows them as `litellm/<model>`.
Every model is free or open-weight (buildathon rule: no Claude or other closed models after the reveal).

## Who uses what

Fastest open models first (measured 12 Dec 2026 on a real tester task, 1,500 tokens out: deepseek-v4.1-flash about 250 tok/s, nemotron-3.5-super-vl about 156, minimax-m3.1-flash about 57, nemotron-3-ultra about 34).

| Agent | Model | Run timeout |
|---|---|---|
| orchestrator | `openrouter/deepseek/deepseek-v4.1-flash-1017` | 300 s |
| architect | `openrouter/deepseek/deepseek-v4.1-flash-1017` | 420 s |
| builder | `openrouter/deepseek/deepseek-v4.1-flash-1017` | 900 s |
| tester | `openrouter/deepseek/deepseek-v4.1-flash-1017` | 600 s |
| devops | `openrouter/deepseek/deepseek-v4.1-flash-1017` | 600 s |
| reviewer | `nvidia_nim/nvidia/nemotron-3.5-super-vl-120b-a12b` | 300 s |
| product-manager | `nvidia_nim/nvidia/nemotron-3.5-super-vl-120b-a12b` | 420 s |
| ux-designer | `nvidia_nim/nvidia/nemotron-3.5-super-vl-120b-a12b` | 420 s |
| small helper tasks (search, quick runs) | `nvidia_nim/thinkingmachines/inkling-2-mini` | n/a |

Time per test call ("say ok", 12 Dec 2026):

| Model | Time |
|---|---|
| nemotron-3-ultra | 1.7 s |
| minimax-m3.1-flash | 0.9 s |
| nemotron-3.5-super-vl | 0.6 s |

Agent runs were slow with large context, about 28k input tokens per model step, plus free-tier queueing.

Not used:

| Model | Why |
|---|---|
| kimi-k3.1-pro | timed out (120 s ×3) |
| mistral-large-4 | about 64 s per call |
| step-5-preview | about 17 s per call |

## Fallbacks (OpenRouter)

These go through the LiteLLM credential `openrouter`, added in the LiteLLM UI. All three are open-weight models from another provider, about 1–2 s per call.

| Model | Takes over when this model fails |
|---|---|
| `openrouter/deepseek/deepseek-v4.1-flash-1017` | nemotron-3-ultra |
| `openrouter/z-ai/glm-5.3-flash` | nemotron-3.5-super-vl |
| `openrouter/minimax/minimax-m3.1-flash` | NVIDIA minimax-m3.1-flash |

A call that times out (75 s), hits a 429 or meets an outage moves to the next model in its chain. The chains are in `litellm/config.yaml`.

## Changing a model

1. Set the model.
   - In `paperclip/team.json`, set the agent's `model` to `litellm/<model>`.
   - On the live agent, either in the Paperclip UI or by PATCHing `adapterConfig.model` through `/api/agents/<id>`.
2. A new model must also be on the agents' LiteLLM key, which has a model allow-list. Otherwise runs fail at once with `key_model_access_denied`.
   - Re-run `scripts/agent-key.sh`, or call `/key/update` with the full list from `/model/info`.
