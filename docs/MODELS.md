# Agent models: OpenAI for testing, NVIDIA free models for the real setup

All models are called through LiteLLM (`http://litellm:4000`), never directly. Paperclip shows them as `litellm/<model>`.

**Now (since 12 Dec 2026, afternoon): back on the NVIDIA NIM free models** (right-hand column). OpenAI (`openai-creds`) was used for testing earlier that day.
We switched because the NVIDIA NIM free models made agent runs slow.

**Later:** switch back to the NVIDIA NIM free models, through the LiteLLM credential `nvidia-nim`.

| Agent | OpenAI model (testing, now) | NVIDIA free model (switch back to this) | Run timeout |
|---|---|---|---|
| orchestrator | `openai/gpt-5.4-mini` | `nvidia_nim/nvidia/nemotron-3-ultra-550b-a55b` | 300 s |
| architect | `openai/gpt-5.4-mini` | `nvidia_nim/nvidia/nemotron-3-ultra-550b-a55b` | 420 s |
| builder | `openai/gpt-5.4-mini` | `nvidia_nim/nvidia/nemotron-3-ultra-550b-a55b` | 900 s |
| tester | `openai/gpt-5.4-mini` | `nvidia_nim/minimaxai/minimax-m3.1-flash` | 600 s |
| reviewer | `openai/gpt-5.4-mini` | `nvidia_nim/nvidia/nemotron-3.5-super-vl-120b-a12b` | 300 s |
| product-manager | `openai/gpt-5.4-mini` | `nvidia_nim/nvidia/nemotron-3.5-super-vl-120b-a12b` | 420 s |
| ux-designer | `openai/gpt-5.4-mini` | `nvidia_nim/nvidia/nemotron-3.5-super-vl-120b-a12b` | 420 s |
| devops | `openai/gpt-5.4-mini` | `nvidia_nim/minimaxai/minimax-m3.1-flash` | 600 s |
| small helper tasks (search, quick runs) | `openai/gpt-5.4-nano` | `nvidia_nim/thinkingmachines/inkling-2-mini` | n/a |

**OpenAI models registered in LiteLLM:**

| Model | Use | Test call time |
|---|---|---|
| `openai/gpt-5.4-mini` | every agent | about 0.9 s |
| `openai/gpt-4.1-mini` | fallback | about 1.5 s |
| `openai/gpt-5.4-nano` | small tasks | |

Fallback chains are in `litellm/config.yaml`.

## How to switch back to NVIDIA

1. In `paperclip/team.json`, set each agent's `model` to `litellm/<NVIDIA model>` from the table above.
2. Apply the same change to the live agents. Use either of these:
   - in the Paperclip UI, open each agent and set its model;
   - PATCH `adapterConfig.model` through `/api/agents/<id>`.
3. Optional: remove the `openai/*` models in the LiteLLM UI (Models + Endpoints) and the `openai/*` lines under `fallbacks` in `litellm/config.yaml`. Then restart LiteLLM.

NVIDIA speed measured per call:

| Model | Time per call | Status |
|---|---|---|
| nemotron-3-ultra | 3–6 s | in use |
| nemotron-3.5-super-vl | about 2 s | in use |
| minimax-m3.1-flash | 2–9 s | in use |
| kimi-k3.1-pro | timed out (120 s ×3) | not used |
| mistral-large-4 | about 64 s | not used |
| step-5-preview | about 17 s | not used |

The slowness came mostly from large agent context (about 28k input tokens per call) plus free-tier queueing.

## Which OpenAI models work on our key

Checked on 12 Dec 2026 with one real call per model through LiteLLM.

**Work:**

| Model | Time per call |
|---|---|
| gpt-4o-mini | 1.3 s |
| gpt-4.1-mini | 1.1 s |
| gpt-5.4-nano | 1.3 s |
| gpt-5.4-mini | 0.9–2.1 s |
| gpt-mini-latest | 1.0 s |
| gpt-5.5 | 1.3 s |
| gpt-5.6-luna | 1.2 s |
| gpt-6-luna | 1.2 s |
| gpt-6-sol | 1.1 s |
| gpt-6.1-terra | 1.4 s |

**Deprecated (OpenAI refuses them):** gpt-4.1-nano, gpt-5-nano, gpt-5-mini, o4-mini.

**No access on this key:** gpt-5.1-codex-mini.

**Failed in an earlier quick test** (reason not recorded): gpt-5.1-mini, gpt-5.2-mini, gpt-5.5-mini.

**How to re-check:**

1. Add a temporary LiteLLM model `openai/*` with the credential `openai-creds`.
2. Call `/v1/chat/completions` once per model name.
3. Delete the wildcard afterwards. It would otherwise let agents call any OpenAI model.

**Note:** LiteLLM's `/v1/models?check_provider_endpoint=true` also lists models from its built-in catalogue, so that list alone does not prove access.

**Agent key:** the agents' LiteLLM key (alias `agent-factory`) has a model allow-list. A new model must be added to it with `/key/update`, or re-run `scripts/agent-key.sh`. Otherwise agent runs fail at once with `key_model_access_denied`.
