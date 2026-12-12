#!/usr/bin/env bash
# Creates a LiteLLM team + virtual key for one project, so every token that project's agents spend is attributed to it.
#   scripts/project-key.sh <project> [max_budget_usd]
# Put the printed key in that project's Paperclip agents (env ANTHROPIC_API_KEY, OPENAI_API_KEY and LITELLM_API_KEY).
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
name="${1:?usage: project-key.sh <project> [max_budget_usd]}"; budget="${2:-}"
url="http://localhost:${LITELLM_PORT:-4000}"; auth="Authorization: Bearer $LITELLM_MASTER_KEY"
curl -sf -X POST "$url/team/new" -H "$auth" -H 'Content-Type: application/json' \
  -d "{\"team_id\":\"$name\",\"team_alias\":\"$name\"${budget:+,\"max_budget\":$budget}}" >/dev/null || echo "(team $name may already exist)"
key=$(curl -sf -X POST "$url/key/generate" -H "$auth" -H 'Content-Type: application/json' \
  -d "{\"team_id\":\"$name\",\"key_alias\":\"proj-$name\",\"models\":[\"factory-default\",\"factory-fast\",\"factory-embed\"],\"metadata\":{\"project\":\"$name\"}}" \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)["key"])')
echo "project: $name"; echo "key:     $key"
