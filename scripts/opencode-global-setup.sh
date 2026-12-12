#!/usr/bin/env bash
# Links the hub's small in-run sub-agents (researcher, runner) into opencode's global agents folder inside the Paperclip container.
# (Paperclip's opencode adapter ignores project config, so global config is the only place for them.) No engine, no plugin:
# everything else an agent uses comes from its per-role config (paperclip/opencode/<role>.json).
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose exec -T -u node paperclip sh -c '
  mkdir -p /paperclip/.config/opencode && cd /paperclip/.config/opencode
  # remove everything an old engine install left behind
  rm -rf plugin command agents
  mkdir agents
  for f in /hub/agents/*.md; do [ -f "$f" ] && ln -s "$f" "agents/$(basename "$f")"; done
  ls -la agents | tail -n +2'
