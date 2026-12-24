#!/bin/sh
# Starts the private Redis, then the API. Database schema is never touched here:
# migrations are a separate operator step (see README.md).
set -eu

(
  while :; do
    redis-server --bind 127.0.0.1 --port 6379 --protected-mode yes \
      --save "" --appendonly no \
      --maxmemory 256mb --maxmemory-policy volatile-lru \
      --dir /tmp --loglevel warning || :
    echo "redis_exited_restarting" >&2
    sleep 1
  done
) &

tries=0
until [ "$(redis-cli -h 127.0.0.1 ping 2>/dev/null)" = "PONG" ]; do
  tries=$((tries + 1))
  if [ "$tries" -ge 100 ]; then
    echo "redis_not_ready" >&2
    exit 1
  fi
  sleep 0.1
done

# --no-proxy-headers: the app reads CF-Connecting-IP itself, so nothing may
#   rewrite the peer address from headers a caller controls.
# --no-access-log: request lines can carry ?email=.
exec uvicorn apps.api.main:app --host 0.0.0.0 --port 8000 \
  --no-proxy-headers --no-access-log --timeout-graceful-shutdown 30
