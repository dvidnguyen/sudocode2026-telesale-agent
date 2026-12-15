FROM node:24-bookworm-slim AS build
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm install -g pnpm@11.22.0
COPY ui/package.json ui/pnpm-lock.yaml ui/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY ui .
ARG API_URL=http://application-api:8000
ARG AGENT_RUNTIME_URL=http://agent-runtime:8080
ENV API_URL=$API_URL AGENT_RUNTIME_URL=$AGENT_RUNTIME_URL
RUN pnpm build
FROM build AS local
USER node
CMD ["pnpm","start","--hostname","0.0.0.0"]
