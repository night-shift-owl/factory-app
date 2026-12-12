#!/usr/bin/env bash
# One command to stand up the whole factory on a fresh machine (cloud VM, laptop, anything with Docker + git):
#   git clone <factory-app repo> && cd factory-app
#   bash scripts/setup.sh      # creates .env + secrets; then put NVIDIA_API_KEY (build.nvidia.com), GITHUB_PAT (the bot's), NPM_THERIXAI_TOKEN, POTATO_ACCESS_TOKEN in it;
#                            # on a server also FACTORY_PUBLIC_URL (for example https://factory.example.com)
#   bash scripts/cloud-setup.sh
# It: clones the hub next to this folder, generates secrets, starts the stack, builds the Paperclip
# instance from git (models, company, 8 agents with their prompts and tool configs), creates the restricted agent key,
# restarts Paperclip with it, and prints where to log in. Safe to re-run (after changing a prompt in paperclip/roles/, for example).
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f .env ] || cp .env.example .env
set -a; . ./.env; set +a
HUB_DIR="${HUB_DIR:-../factory-hub}"
if [ ! -d "$HUB_DIR/.git" ]; then
  [ -n "${GITHUB_PAT:-}" ] || { echo "the hub is private: put the bot's GITHUB_PAT in .env, or clone it yourself to $HUB_DIR"; exit 1; }
  git -c http.extraheader="Authorization: Basic $(printf 'x-access-token:%s' "$GITHUB_PAT" | base64 | tr -d '\n')" \
      clone --recurse-submodules "${HUB_REPO_URL:-https://github.com/night-shift-owl/factory-hub.git}" "$HUB_DIR"
fi
bash scripts/setup.sh >/dev/null
set -a; . ./.env; set +a
[ -n "${NVIDIA_API_KEY:-}" ] || echo "note: NVIDIA_API_KEY is empty: add the models in the LiteLLM UI yourself (credential name: nvidia-nim)"
docker compose up -d --build
echo "waiting for the stack..."; sleep 25
bash scripts/opencode-global-setup.sh >/dev/null
docker compose --profile setup run --rm paperclip-setup
bash scripts/agent-key.sh | tail -1
docker compose up -d paperclip
echo
echo "Ready. Paperclip : ${FACTORY_PUBLIC_URL:-http://localhost:3100}   (login ${FACTORY_ADMIN_EMAIL:-admin@nightshift.local}, password in .env: FACTORY_ADMIN_PASSWORD)"
echo "       LiteLLM   : http://localhost:${LITELLM_PORT:-4000}/ui"
echo "       Control   : ${FACTORY_PUBLIC_URL:-http://localhost:3100}/status/"
