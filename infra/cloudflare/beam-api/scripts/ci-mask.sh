#!/usr/bin/env bash
# GitHub Actions only. Hides the account id and the workers.dev host in the job
# log, then saves the Worker's URL as BEAM_API_URL for later steps. Run this
# before any command that prints wrangler output.
set -euo pipefail

# shellcheck source=infra/cloudflare/beam-api/scripts/lib-account.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib-account.sh"

beam_require_account
echo "::add-mask::$CLOUDFLARE_ACCOUNT_ID"
subdomain="$(beam_api_get "/accounts/$CLOUDFLARE_ACCOUNT_ID/workers/subdomain" |
  node "$BEAM_SCRIPTS/cloudflare-json.mjs" subdomain)" ||
  beam_die "could not read the account's workers.dev subdomain"
echo "::add-mask::$subdomain"
echo "BEAM_API_URL=https://beam-api.$subdomain.workers.dev" >>"$GITHUB_ENV"
