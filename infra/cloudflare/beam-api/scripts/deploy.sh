#!/usr/bin/env bash
# Build the image and deploy the Worker.
#
#   deploy.sh --migrations-applied [--stopped]
#   deploy.sh --dry-run
#
# --migrations-applied  You confirm the database schema is already up to date.
#                       This script never changes or checks the schema.
# --stopped             Deploy with the container switched off (SERVICE_STATE=stop).
# --dry-run             Build and check only. No login, nothing uploaded.
set -euo pipefail

# shellcheck source=infra/cloudflare/beam-api/scripts/lib-account.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib-account.sh"

migrations_applied=0
dry_run=0
args=(--containers-rollout=immediate)
while [ $# -gt 0 ]; do
  case "$1" in
    --migrations-applied) migrations_applied=1 ;;
    --stopped) args+=(--var SERVICE_STATE:stop) ;;
    --dry-run) dry_run=1 ;;
    *) beam_die "unknown option: $1 (use --migrations-applied, --stopped, --dry-run)" ;;
  esac
  shift
done

node "$BEAM_SCRIPTS/check-config.mjs" "$BEAM_DIR/wrangler.jsonc" ||
  beam_die "wrangler.jsonc must not attach a domain or name an account. Domains are moved by hand; see README.md."

if [ "$dry_run" -eq 1 ]; then
  beam_wrangler deploy "${args[@]}" --dry-run
  exit 0
fi

beam_require_account
[ "$migrations_applied" -eq 1 ] ||
  beam_die "apply the pending database migrations first (README.md), then add --migrations-applied."
beam_wrangler deploy "${args[@]}"
