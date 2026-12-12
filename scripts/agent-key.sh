#!/usr/bin/env bash
# S6: agents never hold LiteLLM's master key. This creates ONE restricted virtual key for the factory's agents:
#   - only the open models LiteLLM has (ns.py models proves they are all free/open)
#   - a request-rate cap that protects the free tier (RPM_LIMIT, default 35 of NVIDIA's ~40)
#   - no admin rights (cannot add models, read other keys or change anything)
# and stores it in .env as AGENT_LITELLM_KEY (docker-compose passes it to Paperclip/opencode). Run, then `docker compose up -d`.
# Free models cost $0 per token, so a dollar budget would never trigger; spend is counted in tokens instead
# (status report + run report) and capped by rate.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
export HUB_DIR="${HUB_DIR:-../factory-hub}"
url="http://localhost:${LITELLM_PORT:-4000}"; auth="Authorization: Bearer $LITELLM_MASTER_KEY"
bash scripts/litellm-aliases.sh >/dev/null
LITELLM_URL="$url" python3 "${HUB_DIR:-../factory-hub}/scripts/ns.py" models >/dev/null || { echo "a non-open model is configured: run  python3 "${HUB_DIR:-../factory-hub}/scripts/ns.py" models --enforce  first"; exit 1; }
old=$(curl -s "$url/key/list?key_alias=agent-factory" -H "$auth" | python3 -c 'import sys,json;d=json.load(sys.stdin);print(" ".join(d.get("keys",[]) if isinstance(d,dict) else []))' 2>/dev/null || true)
[ -n "$old" ] && curl -s -X POST "$url/key/delete" -H "$auth" -H 'Content-Type: application/json' -d "{\"key_aliases\":[\"agent-factory\"]}" >/dev/null || true
# every model LiteLLM has (the guard above already proved they are all open/free); embeddings included
models=$(curl -sf "$url/model/info" -H "$auth" | python3 -c 'import sys,json;print(json.dumps(sorted({m["model_name"] for m in json.load(sys.stdin)["data"]})))')
key=$(curl -sf -X POST "$url/key/generate" -H "$auth" -H 'Content-Type: application/json' \
  -d "{\"key_alias\":\"agent-factory\",\"models\":$models,\"rpm_limit\":${RPM_LIMIT:-35},\"metadata\":{\"purpose\":\"factory agents\"}}" \
  | python3 -c 'import sys,json;print(json.load(sys.stdin)["key"])')
python3 - "$key" <<'PY'
import sys,re
s=open('.env').read(); s=re.sub(r'^AGENT_LITELLM_KEY=.*\n','',s,flags=re.M).rstrip('\n')+'\nAGENT_LITELLM_KEY='+sys.argv[1]+'\n'; open('.env','w').write(s)
PY
echo "✔ agent key written to .env (AGENT_LITELLM_KEY, ${#key} chars). Now: docker compose up -d"
