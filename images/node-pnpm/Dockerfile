# Node 22 with pnpm 10 already activated (corepack would otherwise download pnpm on every new container).
# Built locally by scripts/prepull-images.sh as nightshift/node:22-pnpm10. Agents use it for pnpm workspaces.
FROM node:22-slim
RUN corepack enable && corepack prepare pnpm@10 --activate && pnpm --version \
 && apt-get update && apt-get install -y --no-install-recommends git ca-certificates && rm -rf /var/lib/apt/lists/*
ENV PNPM_HOME=/pnpm PATH=/pnpm:$PATH CI=true
