# Rafiq WhatsApp bridge — Node whatsapp-web.js service
# Public image: bnnasser/rafiq-whatsapp-bridge
#
# The bridge keeps a logged-in WhatsApp session in .wwebjs_auth;
# compose mounts that as a named volume so the QR scan survives
# restarts. The session is a credential: never bake it into an image
# (see .dockerignore in this directory).

FROM node:22-bookworm-slim

ENV NODE_ENV=production \
    PUPPETEER_SKIP_DOWNLOAD=true \
    PUPPETEER_EXECUTABLE_PATH=/usr/bin/chromium

# System Chromium for whatsapp-web.js/Puppeteer + wget for healthcheck.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        chromium \
        fonts-noto-core \
        wget \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Dependencies first for layer caching. There is no committed
# package-lock.json yet, so `npm install` is used; commit a lockfile
# and switch to `npm ci --omit=dev` for reproducible builds.
COPY package*.json ./
RUN npm install --omit=dev --no-fund --no-audit \
    && npm cache clean --force

COPY server.js handler.js sender.js cleanup.js ./

RUN mkdir -p .wwebjs_auth .wwebjs_cache data \
    && chown -R node:node /app

USER node
EXPOSE 3001

HEALTHCHECK --interval=30s --timeout=10s --start-period=90s --retries=3 \
    CMD wget -qO- http://127.0.0.1:3001/status | grep -qi ready || exit 1

CMD ["node", "server.js"]
