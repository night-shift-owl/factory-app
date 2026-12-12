#!/usr/bin/env bash
# What did the factory spend? Reads LiteLLM's own spend log (table LiteLLM_SpendLogs).
#   scripts/cost-report.sh              per project (team), last 7 days; rows with no team = "unattributed"
#   scripts/cost-report.sh sessions     per session id (needs x-litellm-trace-id / x-*-session-id from the tool)
#   scripts/cost-report.sh models       per project and model
set -euo pipefail
cd "$(dirname "$0")/.."
q() { docker compose exec -T postgres psql -U nightshift -d litellm -c "$1"; }
case "${1:-projects}" in
  projects) q "SELECT COALESCE(NULLIF(team_id,''),'unattributed') AS project, count(*) AS calls, sum(total_tokens) AS tokens, round(sum(spend)::numeric,4) AS usd
               FROM \"LiteLLM_SpendLogs\" WHERE \"startTime\" > now() - interval '7 days' GROUP BY 1 ORDER BY usd DESC;" ;;
  sessions) q "SELECT COALESCE(NULLIF(team_id,''),'unattributed') AS project, session_id, count(*) AS calls, sum(total_tokens) AS tokens, round(sum(spend)::numeric,4) AS usd, min(\"startTime\") AS started
               FROM \"LiteLLM_SpendLogs\" WHERE session_id IS NOT NULL AND \"startTime\" > now() - interval '7 days' GROUP BY 1,2 ORDER BY started DESC LIMIT 50;" ;;
  models)   q "SELECT COALESCE(NULLIF(team_id,''),'unattributed') AS project, model, count(*) AS calls, sum(total_tokens) AS tokens, round(sum(spend)::numeric,4) AS usd
               FROM \"LiteLLM_SpendLogs\" WHERE \"startTime\" > now() - interval '7 days' GROUP BY 1,2 ORDER BY usd DESC;" ;;
  *) echo "usage: cost-report.sh [projects|sessions|models]"; exit 1 ;;
esac
