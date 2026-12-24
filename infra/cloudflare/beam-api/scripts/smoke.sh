#!/usr/bin/env bash
# Read-only check of a deployed API.
#
#   smoke.sh https://<host>
#
# The first request may wait for provisioning, so it is retried for 5 minutes.
set -euo pipefail

base="${1:-}"
base="${base%/}"
case "$base" in
  http://* | https://*) ;;
  *)
    echo "usage: smoke.sh https://<host>" >&2
    exit 2
    ;;
esac
wait_seconds="${SMOKE_WAIT_SECONDS:-300}"
origin="https://smoke-check.example"

# Prints the HTTP status, or 000 when there was no answer.
status() {
  curl --silent --output /dev/null --max-time 40 --write-out '%{http_code}' "$@" || true
}

started=$SECONDS
until [ "$(status "$base/health")" = "200" ]; do
  if [ $((SECONDS - started)) -ge "$wait_seconds" ]; then
    echo "FAIL /health did not answer 200 within ${wait_seconds}s" >&2
    exit 1
  fi
  sleep 5
done
echo "ok   /health"

failed=0
for path in /health/ready /pixel/tracker.js /openapi.json; do
  code="$(status "$base$path")"
  if [ "$code" = "200" ]; then
    echo "ok   $path"
  else
    echo "FAIL $path answered $code" >&2
    failed=1
  fi
done

preflight="$(curl --silent --include --max-time 40 --request OPTIONS \
  --header "Origin: $origin" --header "Access-Control-Request-Method: POST" \
  "$base/api/v1/events/ingest" | tr -d '\r' || true)"
if grep -Eq '^HTTP/[0-9.]+ 200' <<<"$preflight" &&
  grep -Fiqx "access-control-allow-origin: $origin" <<<"$preflight"; then
  echo "ok   ingest preflight"
else
  echo "FAIL ingest preflight" >&2
  failed=1
fi

exit "$failed"
