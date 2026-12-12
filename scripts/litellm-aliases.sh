#!/usr/bin/env bash
# Creates the public model names the rest of the hub uses (idempotent), all on open models through the saved
# LiteLLM credential `nvidia-nim`:
#   factory-default  big model: the builder / manager, design, hard code
#   factory-fast     small model: research, test runs, review, summaries
#   factory-embed    embeddings for apps (Qdrant / RAG)
# Change what they point at here (or in the LiteLLM UI) and nothing else needs to change.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
url="http://localhost:${LITELLM_PORT:-4000}"; auth="Authorization: Bearer $LITELLM_MASTER_KEY"
have=$(curl -sf "$url/model/info" -H "$auth" | python3 -c 'import sys,json;print(" ".join(m["model_name"] for m in json.load(sys.stdin)["data"]))')
add() { # alias model [mode]
  case " $have " in *" $1 "*) echo "= $1 exists"; return;; esac
  body=$(python3 - "$@" <<'PY'
import json,sys
a,m=sys.argv[1:3]; mode=sys.argv[3] if len(sys.argv)>3 else None; it=sys.argv[4] if len(sys.argv)>4 else None
d={"model_name":a,"litellm_params":{"model":m,"litellm_credential_name":"nvidia-nim"}}
if it: d["litellm_params"]["input_type"]=it
if mode: d["model_info"]={"mode":mode}
print(json.dumps(d))
PY
)
  curl -sf -X POST "$url/model/new" -H "$auth" -H 'Content-Type: application/json' -d "$body" >/dev/null && echo "+ $1 -> $2" || echo "! could not add $1"
}
add factory-default nvidia_nim/nvidia/nemotron-3-ultra-550b-a55b
add factory-fast    nvidia_nim/thinkingmachines/inkling-2-mini
add factory-embed   nvidia_nim/nvidia/nemotron-3.5-embed-1b embedding passage
