#!/usr/bin/env bash
# Build the website for Cloudflare Workers and deploy it. See CLOUDFLARE.md.
#
#   cloudflare-deploy.sh            build, deploy, check
#   cloudflare-deploy.sh --dry-run  build only; no login, nothing uploaded
#
# NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY must be set. It is public (it is in every
# page), but the build cannot guess it. Domains are never touched here.
set -euo pipefail

web="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export WRANGLER_BIN="$web/node_modules/.bin/wrangler"
# shellcheck source=infra/cloudflare/beam-api/scripts/lib-account.sh
. "$web/../../infra/cloudflare/beam-api/scripts/lib-account.sh"
# lib-account.sh runs wrangler in the API folder; this script deploys the web one.
BEAM_DIR="$web"
cd "$web"

dry_run=0
case "${1:-}" in
  "") ;;
  --dry-run) dry_run=1 ;;
  *) beam_die "unknown option: $1 (use --dry-run)" ;;
esac

node "$BEAM_SCRIPTS/check-config.mjs" wrangler.jsonc ||
  beam_die "wrangler.jsonc must not attach a domain or name an account; see CLOUDFLARE.md."
[ -n "${NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY:-}" ] ||
  beam_die "set NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY. Without it the dashboard is built with no sign-in."

export NEXT_PUBLIC_API_URL="${NEXT_PUBLIC_API_URL:-https://api.getbeam.fyi}"
export NEXT_PUBLIC_SITE_URL="${NEXT_PUBLIC_SITE_URL:-https://getbeam.fyi}"
release="$(git rev-parse HEAD)"
export NEXT_PUBLIC_RELEASE_SHA="$release" NEXT_TELEMETRY_DISABLED=1

if [ "$dry_run" -eq 0 ]; then
  case "$NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY" in
    pk_live_*) ;;
    *) beam_die "the Clerk key is not a live key (pk_live_...)." ;;
  esac
  # The new site starts with an empty cache. While the API is down every blog
  # page would fail, and search engines would drop them.
  posts="$(curl --silent --max-time 40 "$NEXT_PUBLIC_API_URL/api/v1/blog/posts?limit=1" |
    node -e 'let s="";process.stdin.on("data",d=>s+=d).on("end",()=>{try{console.log(JSON.parse(s).posts.length)}catch{console.log(0)}})')"
  [ "$posts" -gt 0 ] ||
    beam_die "the API at $NEXT_PUBLIC_API_URL returns no blog posts. Bring the API up first."
  beam_require_account
fi

npx opennextjs-cloudflare build

if [ "$dry_run" -eq 1 ]; then
  beam_wrangler deploy --dry-run
  exit 0
fi

bucket="$(node --input-type=module -e "
  import { readFileSync } from 'node:fs';
  import { parseJsonc } from '$BEAM_SCRIPTS/jsonc.mjs';
  console.log(parseJsonc(readFileSync('wrangler.jsonc', 'utf8')).r2_buckets[0].bucket_name)")"
beam_wrangler r2 bucket info "$bucket" >/dev/null 2>&1 ||
  beam_wrangler r2 bucket create "$bucket"

npx opennextjs-cloudflare deploy -- --var "NEXT_PUBLIC_RELEASE_SHA:$release"

secrets="$(beam_wrangler secret list)" || beam_die "deployed, but could not list the secrets on beam-web."
[[ "$secrets" == *'"CLERK_SECRET_KEY"'* ]] ||
  beam_die "deployed, but CLERK_SECRET_KEY is not set on beam-web, so pages will fail. See CLOUDFLARE.md, step 2."
