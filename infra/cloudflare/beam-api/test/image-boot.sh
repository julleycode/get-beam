#!/usr/bin/env bash
# Boots the real image the way the Worker does and checks it end to end.
#
#   image-boot.sh IMAGE baseline|all        needs DATABASE_URL (schema at head)
#   image-boot.sh IMAGE empty-database      needs DATABASE_URL (no tables)
#
# DATABASE_URL must be a DISPOSABLE local database. External APIs are mocked.
set -euo pipefail

image="$1"
mode="$2"
here="$(cd "$(dirname "$0")" && pwd)"
: "${DATABASE_URL:?set DATABASE_URL to a disposable local database}"
case "$DATABASE_URL" in
  *@localhost:* | *@127.0.0.1:*) ;;
  *) echo "refusing: DATABASE_URL is not local" >&2; exit 2 ;;
esac
profile="$mode"
[ "$mode" = "empty-database" ] && profile=all
soak_seconds="${SOAK_SECONDS:-100}"
port="${PORT:-18000}"
name="beam-api-boot-$$"
site="site_boot_$$"
caller="203.0.113.77"
base="http://127.0.0.1:$port"
# The database is on the host, so the container reaches it by this name.
container_dsn="$(sed -E 's/@(localhost|127\.0\.0\.1):/@host.docker.internal:/' <<<"$DATABASE_URL")"
psql_dsn="${DATABASE_URL/postgresql+asyncpg/postgresql}"

sql() { docker run --rm --network host postgres:16-alpine psql "$psql_dsn" -qtAX -v ON_ERROR_STOP=1 -c "$1"; }
code() { curl -s -o /dev/null -w '%{http_code}' --max-time 20 "$@"; }
check() { # label, actual, expected
  if [ "$2" = "$3" ]; then echo "ok   $1 = $2"; else echo "FAIL $1 = $2, expected $3" >&2; exit 1; fi
}
cleanup() {
  status=$?
  [ "$status" -eq 0 ] || docker logs --tail 40 "$name" >&2 || true
  docker rm -f "$name" >/dev/null 2>&1 || true
  exit "$status"
}
trap cleanup EXIT

DATABASE_URL="$container_dsn" node "$here/print-container-env.ts" "$profile" |
  docker run -d --name "$name" --cpus 0.5 -m 4g -p "127.0.0.1:$port:8000" \
    --add-host host.docker.internal:host-gateway \
    --env-file /dev/stdin -e MOCK_EXTERNAL_APIS=true "$image" >/dev/null

start=$(date +%s)
until [ "$(code "$base/health")" = "200" ]; do
  [ $(($(date +%s) - start)) -lt 90 ] || { echo "FAIL no healthy answer in 90s" >&2; exit 1; }
  sleep 0.5
done
echo "ok   healthy after $(($(date +%s) - start))s"

# /health does not touch the database. Without this check, "no tables created"
# would also be true for an API that never reached its database.
check "/health/ready" "$(code "$base/health/ready")" 200

if [ "$mode" = "empty-database" ]; then
  sleep 5
  check "tables created" "$(sql "select count(*) from information_schema.tables where table_schema='public'")" 0
  exit 0
fi

check "/pixel/tracker.js" "$(code "$base/pixel/tracker.js")" 200
sql "insert into sites (id, site_id, user_id, name, url, pixel_verified, daily_resolution_budget)
     values (gen_random_uuid(), '$site', gen_random_uuid(), 'boot', 'https://shop.example', false, 50)"
event="{\"site_id\":\"$site\",\"visitor_id\":\"v-boot\",\"session_id\":\"s-boot\",\"events\":[{\"type\":\"pageview\",\"url\":\"https://shop.example/\",\"ts\":\"$(date -u +%Y-%m-%dT%H:%M:%SZ)\"}]}"
# Without a browser's User-Agent the API drops the request as a bot, unread.
browser='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36'
check "ingest" "$(code -X POST "$base/api/v1/events/ingest" -H 'Content-Type: application/json' -A "$browser" \
  -H "CF-Connecting-IP: $caller" -H 'X-Forwarded-For: 198.51.100.1' -d "$event")" 204
check "stored caller" "$(sql "select host(ip_address::inet) from events where site_id='$site'")" "$caller"
check "oversized chunked body" "$(head -c 400000 /dev/zero | tr '\0' a |
  code -X POST "$base/api/v1/events/ingest" -H 'Transfer-Encoding: chunked' -A "$browser" \
    -H 'Content-Type: application/json' --data-binary @-)" 413

docker exec "$name" python -c "
import os, signal
for pid in filter(str.isdigit, os.listdir('/proc')):
    if open(f'/proc/{pid}/comm').read().strip() == 'redis-server':
        os.kill(int(pid), signal.SIGKILL)"
sleep 3
check "redis after a kill" "$(docker exec "$name" redis-cli ping)" PONG
check "redis eviction policy" "$(docker exec "$name" redis-cli config get maxmemory-policy | tail -1)" volatile-lru

sleep "$soak_seconds"
check "/health after ${soak_seconds}s" "$(code "$base/health")" 200
check "tracebacks" "$(docker logs "$name" 2>&1 | grep -c '^Traceback' || true)" 0
echo "     memory: $(docker stats --no-stream --format '{{.MemUsage}}' "$name")"

start=$(date +%s)
docker stop -t 30 "$name" >/dev/null
elapsed=$(($(date +%s) - start))
[ "$elapsed" -lt 5 ] || { echo "FAIL stop took ${elapsed}s" >&2; exit 1; }
echo "ok   stopped in ${elapsed}s"
check "exit code" "$(docker inspect -f '{{.State.ExitCode}}' "$name")" 143
