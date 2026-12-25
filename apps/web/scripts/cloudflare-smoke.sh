#!/usr/bin/env bash
# Read-only check of a deployed website: cloudflare-smoke.sh https://<host>
set -euo pipefail

base="${1:-}"
base="${base%/}"
case "$base" in
  http://* | https://*) ;;
  *)
    echo "usage: cloudflare-smoke.sh https://<host>" >&2
    exit 2
    ;;
esac
failed=0

expect() { # path, status, text the page must contain
  local out code body
  out="$(curl --silent --max-time 40 --write-out '\n%{http_code}' "$base$1" || true)"
  code="${out##*$'\n'}"
  body="${out%$'\n'*}"
  if [ "$code" = "$2" ] && [[ "$body" == *"$3"* ]]; then
    echo "ok   $1"
  else
    echo "FAIL $1 answered $code (expected $2, containing '$3')" >&2
    failed=1
  fi
}

expect / 200 "Beam"
expect /onboarding 200 "<html"
expect /pricing 200 "Beam"
expect /apply 200 "Beam"
expect /blog 200 'href="/blog/'
expect /sitemap.xml 200 "/blog/"
expect /robots.txt 200 "Sitemap"
expect /blog/this-post-does-not-exist 404 ""
exit "$failed"
