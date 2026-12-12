#!/usr/bin/env bash
# Pre-pulls the pinned images project stacks use, so `stack.sh up` starts containers without downloading anything.
# Keep this list in step with "Local images" in paperclip/roles/devops.md. Re-run after changing it.
set -u
IMAGES=(
  node:22-slim node:22-alpine              # buildathon API/web (Node 22)
  postgres:17-alpine                       # buildathon database
  mongo:7                                  # document database
  redis:7-alpine                           # cache / queues
  nginx:1.27-alpine                        # static sites
  python:3.12-alpine python:3.12-slim      # Python apps
)
for i in "${IMAGES[@]}"; do docker image inspect "$i" >/dev/null 2>&1 && echo "have   $i" || { echo "pull   $i"; docker pull -q "$i" >/dev/null && echo "pulled $i" || echo "FAILED $i"; }; done
docker build -q -t nightshift/node:22-pnpm10 "$(dirname "$0")/../images/node-pnpm" >/dev/null && echo "built  nightshift/node:22-pnpm10 (pnpm $(docker run --rm nightshift/node:22-pnpm10 pnpm --version))"
