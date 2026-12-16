# Reverse proxy + static web app. Build context: repository root (see compose.yaml).
# Multi-arch base images: builds on x86-64 (Hetzner) and ARM64 (Oracle Ampere) alike.
# Pin by digest before distribution (SECURITY.md).

FROM node:22-alpine AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

# Caddy with the rate-limit module (FECHAMENTO-v0.3 risk 2: no rate limiting in the API).
FROM caddy:2.11.9-builder-alpine AS caddy
RUN xcaddy build v2.11.9 \
    --with github.com/mholt/caddy-ratelimit@v0.1.1-0.20260612195517-5625512f24f6

FROM caddy:2.11.9-alpine
COPY --from=caddy /usr/bin/caddy /usr/bin/caddy
COPY --from=web /web/dist /srv/web
COPY deploy/caddy/Caddyfile deploy/caddy/sites.caddy /etc/caddy/
