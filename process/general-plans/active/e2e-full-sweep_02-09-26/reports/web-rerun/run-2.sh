#!/bin/bash
# Run 2 — targeted re-run of each failing spec file individually, warm routes.
# Committed config, no edits. Evidence copied aside per spec.
cd /Users/apple/getbeam/apps/web || exit 1
R=/Users/apple/getbeam/process/general-plans/active/e2e-full-sweep_02-09-26/reports/web-rerun
export NEXT_PUBLIC_API_URL="http://localhost:8000"

for spec in blog.spec.ts connectors-ads.spec.ts linkedin-connect-wizard.spec.ts onboarding-canary.spec.ts onboarding.spec.ts; do
  base="${spec%.spec.ts}"
  echo "########## RUN2 SPEC: $spec ##########"
  PLAYWRIGHT_JSON_OUTPUT_NAME="$R/results-run2-$base.json" \
    npx playwright test "$spec" \
      --reporter=list,json \
      --output="$R/test-results-run-2-$base" \
      2>&1
  echo "########## END $spec ##########"
done
echo "RUN2_COMPLETE"
