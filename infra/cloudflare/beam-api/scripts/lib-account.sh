# shellcheck shell=bash
# Sourced by the other scripts. Picks the Cloudflare account that owns the
# getbeam.fyi zone, so nothing can be deployed to another account by accident.
# Works with bash 3.2 (macOS).

BEAM_ZONE="getbeam.fyi"
BEAM_SCRIPTS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BEAM_DIR="$(dirname "$BEAM_SCRIPTS")"
# The version pinned in package-lock.json. WRANGLER_BIN replaces it in tests.
BEAM_WRANGLER="${WRANGLER_BIN:-$BEAM_DIR/node_modules/.bin/wrangler}"
export WRANGLER_SEND_METRICS=false

beam_die() {
  echo "ERROR: $*" >&2
  exit 1
}

[ -x "$BEAM_WRANGLER" ] || beam_die "wrangler is not installed. Run: (cd $BEAM_DIR && npm ci)"

beam_wrangler() {
  (cd "$BEAM_DIR" && "$BEAM_WRANGLER" "$@")
}

# GET a Cloudflare API path. The token goes through curl's config on stdin, so
# it never shows up in the process list. Needs BEAM_TOKEN.
beam_api_get() {
  printf 'header = "Authorization: Bearer %s"\n' "$BEAM_TOKEN" |
    curl --silent --show-error --max-time 30 --config - \
      "https://api.cloudflare.com/client/v4$1"
}

# Sets BEAM_TOKEN (not exported) and exports CLOUDFLARE_ACCOUNT_ID. The export
# also overrides any account remembered in .wrangler/cache. Never prints the id.
beam_require_account() {
  local account
  BEAM_TOKEN="${CLOUDFLARE_API_TOKEN:-}"
  if [ -z "$BEAM_TOKEN" ]; then
    BEAM_TOKEN="$(beam_wrangler auth token --json 2>/dev/null |
      node "$BEAM_SCRIPTS/cloudflare-json.mjs" token)" ||
      beam_die "not logged in to Cloudflare. Run: (cd $BEAM_DIR && npx wrangler login)"
  fi
  account="$(beam_api_get "/zones?name=$BEAM_ZONE&status=active" |
    node "$BEAM_SCRIPTS/cloudflare-json.mjs" zone-account "$BEAM_ZONE")" ||
    beam_die "this Cloudflare login cannot see exactly one active $BEAM_ZONE zone, so it is the wrong account. Log in with the account that owns $BEAM_ZONE."
  export CLOUDFLARE_ACCOUNT_ID="$account"
  echo "Account check passed: this login owns $BEAM_ZONE." >&2
}
