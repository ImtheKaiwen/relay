# The Relay web backend with the browser build of the UI. No key, model or user data inside.
FROM node:24-bookworm-slim AS ui
WORKDIR /src
RUN corepack enable
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY apps/desktop apps/desktop
COPY packages packages
RUN pnpm install --frozen-lockfile --filter "@relay/desktop..." \
 && pnpm --filter @relay/desktop build:web-app

FROM python:3.11-slim-bookworm AS runtime-deps
# git: the Gateway dependency is pinned to a commit of its public repository.
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir "uv==0.13.7"
WORKDIR /app
COPY services/relay-runtime/pyproject.toml services/relay-runtime/uv.lock services/relay-runtime/README.md ./
# No default groups: the emotion libraries do not belong in the web image.
RUN uv sync --locked --no-default-groups --no-install-project

FROM python:3.11-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/src \
    PATH=/app/.venv/bin:$PATH \
    RELAY_WEB_HOST=0.0.0.0 RELAY_WEB_PORT=8080 \
    RELAY_WEB_STATIC_DIR=/app/web RELAY_WEB_DATA_DIR=/data
RUN useradd --uid 10001 --create-home relay && mkdir /data && chown relay /data
COPY --from=runtime-deps /app/.venv /app/.venv
COPY services/relay-runtime/src /app/src
COPY --from=ui /src/apps/desktop/dist-web /app/web
USER relay
EXPOSE 8080
VOLUME ["/data"]
HEALTHCHECK --interval=15s --timeout=3s --start-period=30s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/healthz', timeout=2)"]
CMD ["python", "-m", "relay_runtime.web.server"]
