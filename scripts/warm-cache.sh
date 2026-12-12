#!/usr/bin/env bash
# Fills the shared package cache (Docker volume nightshift-pkg-cache, mounted at /cache in every project container by the
# stack runner) with the libraries of the buildathon stack, so an agent's `pnpm install` / `npm install` takes them from the cache.
# Uses the private registry values from .env (SUNSET_SCOPE, NPM_THERIXAI_TOKEN); never prints them. Re-run any time: it only adds.
set -u
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
docker volume create nightshift-pkg-cache >/dev/null
PKGS='{
  "name": "warm", "private": true, "type": "module",
  "dependencies": {
    "fastify": "^5", "@fastify/jwt": "^9", "@fastify/cors": "^11", "@fastify/cookie": "^11", "drizzle-orm": "^0.44", "pg": "^8",
    "postgres": "^3", "zod": "^3", "bcryptjs": "^3", "dotenv": "^17",
    "react": "^19", "react-dom": "^19", "react-router": "^7", "react-router-dom": "^7", "@tanstack/react-query": "^5"
  },
  "devDependencies": {
    "typescript": "^5", "tsx": "^4", "drizzle-kit": "^0.31", "@types/node": "^22", "@types/pg": "^8", "@types/react": "^19", "@types/react-dom": "^19",
    "vite": "^7", "@vitejs/plugin-react": "^5", "vitest": "^4", "@testing-library/react": "^16", "@testing-library/jest-dom": "^6",
    "@testing-library/user-event": "^14", "jsdom": "^27", "eslint": "^9", "@playwright/test": "^1"
  }
}'
docker run --rm -v nightshift-pkg-cache:/cache -e PKGS="$PKGS" -e SCOPE="${SUNSET_SCOPE:-}" -e NPMTOK="${NPM_THERIXAI_TOKEN:-}" \
  -e npm_config_cache=/cache/npm -e npm_config_store_dir=/cache/pnpm-store nightshift/node:22-pnpm10 sh -c '
  set -e; mkdir -p /w && cd /w && printf "%s" "$PKGS" > package.json
  if [ -n "$SCOPE" ] && [ -n "$NPMTOK" ]; then
    printf "%s:registry=https://npm.therixai.com/\n//npm.therixai.com/:_authToken=%s\n" "$SCOPE" "$NPMTOK" > .npmrc
    node -e "const p=require(\"./package.json\");p.dependencies[process.env.SCOPE+\"/sunset-ui\"]=\"*\";require(\"fs\").writeFileSync(\"package.json\",JSON.stringify(p))"
    echo "including the Sunset UI package from the private registry"
  else echo "no SUNSET_SCOPE or NPM_THERIXAI_TOKEN in .env: Sunset UI not cached"; fi
  pnpm install --no-frozen-lockfile --reporter=silent && echo "pnpm store: $(du -sh /cache/pnpm-store | cut -f1)"
  rm -rf node_modules pnpm-lock.yaml && npm install --legacy-peer-deps --no-audit --no-fund --loglevel=error >/dev/null && echo "npm cache: $(du -sh /cache/npm | cut -f1)"
  rm -f .npmrc'
