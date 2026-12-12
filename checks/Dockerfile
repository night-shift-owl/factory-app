# Browser test kit (also serves the Playwright MCP as the browser-mcp service): Chromium + Playwright + axe-core behind a tiny HTTP API (POST /audit, POST /journey).
FROM node:22-bookworm-slim
WORKDIR /work
RUN npm init -y >/dev/null && npm i --no-audit --no-fund @playwright/test @playwright/mcp axe-core \
 && npx playwright install --with-deps chromium && rm -rf /var/lib/apt/lists/*
COPY server.mjs /work/server.mjs
EXPOSE 8095
CMD ["node", "/work/server.mjs"]
