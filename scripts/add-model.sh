#!/usr/bin/env bash
# Registers one more model in LiteLLM without restarting anything. (The model-sync service then makes it
# appear in Paperclip's agent form within about a minute.)
#   scripts/add-model.sh <alias> <litellm-model-id> <api-key> [api-base]
# Examples:
#   NVIDIA NIM : scripts/add-model.sh nim-llama nvidia_nim/meta/llama-3.3-70b-instruct nvapi-xxxx
#   OpenRouter : scripts/add-model.sh or-qwen  openrouter/qwen/qwen3-coder:free        sk-or-xxxx
#   any OpenAI-compatible server: scripts/add-model.sh mine openai/my-model KEY https://host/v1
# The alias is what agents ask for: litellm/<alias> in opencode, <alias> in Claude Code / Codex via the gateway.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
alias="${1:?alias}"; model="${2:?litellm-model-id}"; key="${3:?api-key}"; base="${4:-}"
[[ "$alias" =~ ^[a-zA-Z0-9._-]+$ ]] || { echo "alias: letters, digits, . _ - only"; exit 1; }
url="http://localhost:${LITELLM_PORT:-4000}"
body=$(python3 - "$alias" "$model" "$key" "$base" <<'PY'
import json, sys
a, m, k, b = sys.argv[1:5]
p = {"model": m, "api_key": k}
if b: p["api_base"] = b
print(json.dumps({"model_name": a, "litellm_params": p}))
PY
)
curl -sf -X POST "$url/model/new" -H "Authorization: Bearer $LITELLM_MASTER_KEY" -H 'Content-Type: application/json' -d "$body" >/dev/null \
  || { echo "LiteLLM rejected the model (is it running? is the id right?)"; exit 1; }
echo "✔ $alias → $model registered. Paperclip/opencode model: litellm/$alias (appears within ~1 min)"
echo "  test: curl -s $url/v1/chat/completions -H 'Authorization: Bearer <key>' -H 'Content-Type: application/json' -d '{\"model\":\"$alias\",\"messages\":[{\"role\":\"user\",\"content\":\"hi\"}]}'"
