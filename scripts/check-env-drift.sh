#!/usr/bin/env bash
# Lists credential-shaped settings that apps/api/config.py can read but the root
# .env.example never declares.
#
# Empty output = no drift. Any line printed is a credential a new maintainer
# cannot discover — add it to the handover block in .env.example before shipping.
#
# See docs/ENV_KEYS.md for the rule this enforces.
set -euo pipefail

cd "$(dirname "$0")/.."

CRED_PATTERN='(API_KEY|_SECRET|_TOKEN|PASSWORD|COOKIES_B64|CLIENT_ID|CLIENT_KEY|APP_ID|PIXEL_ID|LICENSE_KEY|HMAC|SELLER_ID|STORE_ID|_KEY$|SERVICE_ROLE)'

declared() {
  grep -oE '^ {4}[a-z_0-9]+:' apps/api/config.py \
    | tr -d ' :' \
    | tr '[:lower:]' '[:upper:]' \
    | grep -E "$CRED_PATTERN" \
    | grep -vE 'TOKEN_BUDGET' \
    | LC_ALL=C sort -u
}

documented() {
  grep -oE '^#?[[:space:]]*[A-Z][A-Z0-9_]+=' .env.example \
    | tr -d '#= ' \
    | LC_ALL=C sort -u
}

missing=$(comm -23 <(declared) <(documented))

if [ -n "$missing" ]; then
  echo "ENV DRIFT — credentials readable by config.py but absent from .env.example:"
  echo "$missing" | sed 's/^/  /'
  exit 1
fi

echo "OK — every credential config.py reads is declared in .env.example."
