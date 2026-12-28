# Nightwire web frontend (Next.js standalone). Build context = frontend/.
FROM node:22-slim AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

FROM node:22-slim AS builder
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
# Baked into the page at build time: the game server's address as the player's browser sees it.
ARG NEXT_PUBLIC_NIGHTWIRE_WS_URL=ws://localhost:8000
ENV NEXT_PUBLIC_NIGHTWIRE_WS_URL=$NEXT_PUBLIC_NIGHTWIRE_WS_URL
RUN npm run build

FROM node:22-slim AS runner
WORKDIR /app
ENV NODE_ENV=production \
    HOSTNAME=0.0.0.0 \
    PORT=3000

RUN useradd --create-home --uid 10001 nightwire
COPY --from=builder --chown=nightwire:nightwire /app/.next/standalone ./
COPY --from=builder --chown=nightwire:nightwire /app/.next/static ./.next/static

USER nightwire
EXPOSE 3000
CMD ["node", "server.js"]
