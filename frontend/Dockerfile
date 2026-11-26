# syntax=docker/dockerfile:1
# Multi-stage Next.js standalone image, runs as a non-root user.
FROM node:26-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

FROM node:26-alpine AS build
WORKDIR /app
# Rewrites (/api/* -> FastAPI) are resolved at build time, so the backend origin is a build arg.
ARG API_ORIGIN=http://backend:8000
ENV API_ORIGIN=$API_ORIGIN NEXT_TELEMETRY_DISABLED=1
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

FROM node:26-alpine AS run
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
# The runtime only needs `node server.js`; drop the bundled npm/npx/corepack (and their transitive CVEs).
RUN addgroup -S app -g 10001 && adduser -S app -u 10001 -G app     && rm -rf /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/corepack               /usr/local/bin/npm /usr/local/bin/npx /usr/local/bin/corepack
COPY --from=build --chown=app:app /app/.next/standalone ./
COPY --from=build --chown=app:app /app/.next/static ./.next/static
COPY --from=build --chown=app:app /app/public ./public
USER app
EXPOSE 3000
HEALTHCHECK --interval=15s --timeout=5s --retries=5 CMD wget -qO- http://127.0.0.1:3000/ru >/dev/null || exit 1
CMD ["node", "server.js"]
