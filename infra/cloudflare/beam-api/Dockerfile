# Beam API for Cloudflare Containers: the API plus a private Redis.
# Build context is the REPO ROOT (image_build_context in wrangler.jsonc), so the
# root .dockerignore applies.
#
# This image never changes the database schema. Apply schema changes by hand
# before deploying (README.md).
ARG BASE_IMAGE=python:3.11-slim-bookworm

FROM redis:7-bookworm AS redis

# Bookworm is pinned because Playwright 1.49 does not know Trixie.
FROM ${BASE_IMAGE}

# 0 skips the browser. Only for local test builds; the shipped image keeps 1.
ARG INSTALL_CHROMIUM=1

WORKDIR /app

COPY --from=redis /usr/local/bin/redis-server /usr/local/bin/redis-cli /usr/local/bin/
ADD --chmod=755 --checksum=sha256:c5b0666b4cb676901f90dfcb37106783c5fe2077b04590973b885950611b30ee \
    https://github.com/krallin/tini/releases/download/v0.19.0/tini-static-amd64 /usr/local/bin/tini

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && if [ "$INSTALL_CHROMIUM" = "1" ]; then \
         playwright install --with-deps chromium && rm -rf /var/lib/apt/lists/*; \
       fi

COPY apps/api/ ./apps/api/
COPY apps/pixel/ ./apps/pixel/
COPY --chmod=755 infra/cloudflare/beam-api/container/entrypoint.sh /usr/local/bin/beam-entrypoint

ENV PYTHONPATH=/app PYTHONUNBUFFERED=1

EXPOSE 8000

# tini reaps Redis and forwards SIGTERM to uvicorn (the entrypoint execs it).
ENTRYPOINT ["/usr/local/bin/tini", "--", "/usr/local/bin/beam-entrypoint"]
