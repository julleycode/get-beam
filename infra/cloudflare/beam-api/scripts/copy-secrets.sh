#!/usr/bin/env bash
# Copy the API's secrets from Railway to the Cloudflare Worker.
#
#   copy-secrets.sh [--apply] [--service NAME] [--environment NAME]
#
# Without --apply nothing is sent: it only shows which names would be copied.
# Only names are printed. Values travel through a pipe and never touch the disk.
set -euo pipefail

# shellcheck source=infra/cloudflare/beam-api/scripts/lib-account.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib-account.sh"

apply=0
railway_args=()
while [ $# -gt 0 ]; do
  case "$1" in
    --apply) apply=1 ;;
    --service | --environment)
      [ $# -ge 2 ] || beam_die "$1 needs a value"
      railway_args+=("$1" "$2")
      shift
      ;;
    *) beam_die "unknown option: $1 (use --apply, --service NAME, --environment NAME)" ;;
  esac
  shift
done

command -v railway >/dev/null || beam_die "the railway command is not installed"

read_railway() {
  # The odd expansion keeps an empty array legal under set -u in bash 3.2.
  railway variables --json ${railway_args[@]+"${railway_args[@]}"} ||
    beam_die "railway could not list the variables. Run 'railway login' and 'railway link', or pass --service and --environment."
}

if [ "$apply" -eq 0 ]; then
  read_railway | node "$BEAM_SCRIPTS/filter-secrets.mjs" report
  echo "Dry run: nothing was sent. Add --apply to copy." >&2
  exit 0
fi

beam_require_account
# The first pass refuses before wrangler is ever started.
read_railway | node "$BEAM_SCRIPTS/filter-secrets.mjs" check
read_railway | node "$BEAM_SCRIPTS/filter-secrets.mjs" send | beam_wrangler secret bulk
echo "Secrets sent. A running container restarts with them within two minutes." >&2
