#!/usr/bin/env bash
# Creates .env with fresh secrets. Safe to re-run: never overwrites a value that is already set.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f .env ] || cp .env.example .env
fill() { # fill KEY with a random value only if empty
  local k="$1"
  if ! grep -qE "^${k}=.+" .env; then
    local v; v="$(openssl rand -hex 32)"
    if grep -q "^${k}=" .env; then sed -i.bak "s|^${k}=.*|${k}=${v}|" .env; else echo "${k}=${v}" >> .env; fi
  fi
}
for k in POSTGRES_PASSWORD SEARXNG_SECRET LITELLM_UI_PASSWORD BETTER_AUTH_SECRET PAPERCLIP_TOOL_ACTION_SIGNING_SECRET STACK_RUNNER_TOKEN; do fill "$k"; done
grep -qE "^LITELLM_MASTER_KEY=.+" .env || sed -i.bak "s|^LITELLM_MASTER_KEY=.*|LITELLM_MASTER_KEY=sk-ns-$(openssl rand -hex 24)|" .env
grep -qE "^FACTORY_ADMIN_EMAIL=.+" .env || echo "FACTORY_ADMIN_EMAIL=admin@nightshift.local" >> .env
grep -qE "^FACTORY_ADMIN_PASSWORD=.+" .env && true || { grep -q "^FACTORY_ADMIN_PASSWORD=" .env && sed -i.bak "s|^FACTORY_ADMIN_PASSWORD=.*|FACTORY_ADMIN_PASSWORD=$(openssl rand -hex 12)|" .env || echo "FACTORY_ADMIN_PASSWORD=$(openssl rand -hex 12)" >> .env; }
rm -f .env.bak
grep -qE "^HUB_HOST_PATH=.+" .env || sed -i.bak "s|^HUB_HOST_PATH=.*|HUB_HOST_PATH=$(cd "${HUB_DIR:-../factory-hub}" \&\& pwd)|" .env
echo "✔ .env ready. Now set NVIDIA_API_KEY (required; from build.nvidia.com) and GITHUB_PAT, NPM_THERIXAI_TOKEN, POTATO_ACCESS_TOKEN, then:  bash scripts/cloud-setup.sh"
