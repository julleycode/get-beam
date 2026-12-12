---
name: e2e-full-sweep
description: "Full e2e + edge-case sweep across every test lane in the repo, 02-09-26"
date: 02-09-26
metadata:
  node_type: note
  type: report-index
---

# E2E Full Sweep — 02-09-26

Full run of every automated test lane in the repo, plus an adversarial hunt for
untested edge cases across the main feature surfaces.

## Environment pinned for this sweep

Every lane runs against **local infrastructure only**. The repo root `.env`
`DATABASE_URL` points at Supabase **production** and `apps/web/.env.local` points
`NEXT_PUBLIC_API_URL` at the **production** Railway API, so every lane exports the
local stack explicitly (shell env overrides both files):

```
DATABASE_URL=postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent
REDIS_URL=redis://localhost:6379/0
APP_ENV=development
NEXT_PUBLIC_API_URL=http://localhost:8000
```

`scripts/e2e-local.sh` applies the same pinning and hard-refuses any non-localhost
host.

**Mid-sweep environment change.** The run started on the docker-compose stack
(`infra-postgres-1` :5433, `infra-redis-1` :6379). The host then rebooted; on relaunch
Docker Desktop's backend crashed ~40s after every start
(`backend crashed ... opening tray: starting electron: sending file descriptors: broken pipe`
in `~/Library/Containers/com.docker.docker/Data/log/host/com.docker.backend.log`) and
could not be recovered from the shell for ~45 min; the engine then came back on its own at
04:26 with the tray still absent. Lanes that had not finished had already been re-launched on
**native Homebrew services** and were left there:

```
# native fallback (web/extension e2e, integration, disposable lanes)
DATABASE_URL=postgresql+asyncpg://retarget:retarget_dev@localhost:5432/<lane-db>
REDIS_URL=redis://localhost:6379/<db>      # disposable lane: its own redis on :6380
APP_ENV=development
NEXT_PUBLIC_API_URL=http://localhost:8000
```

Lane databases on :5432: `retarget_agent` (web e2e — was the "empty-but-stamped decoy",
rebuilt via `stamp base` → `upgrade head`), `retarget_agent_test` (integration),
`retarget_e2e_disposable` (disposable lane, dropped at teardown). `scripts/e2e-local.sh`
and `scripts/e2e-disposable.sh` both hardcode the docker stack and were NOT used in the
native re-run; their localhost-only guard was reproduced by hand.

Completed before the reboot: pytest unit lane, all six gap hunts. Pixel e2e re-ran after
(zero-infra, unaffected).

## Lane ownership and why lanes are split this way

| Lane | Owns | Report |
|---|---|---|
| Web dashboard + browser extension e2e | ports 3000, 8000, 3999; `retarget_agent` on :5432 | `reports/web-extension-e2e_REPORT_02-09-26.md` |
| Pixel tracker e2e | port 8788 | `reports/pixel-e2e_REPORT_02-09-26.md` |
| pytest unit | no infrastructure | `reports/unit-lane_REPORT_02-09-26.md` |
| pytest integration | `retarget_agent_test` on :5432 | `reports/integration-lane_REPORT_02-09-26.md` |
| Disposable e2e (native, no Docker) | `retarget_e2e_disposable` on :5432 + own Redis :6380 | `reports/disposable-e2e_REPORT_02-09-26.md` |

Web e2e and extension e2e both bind **port 3000**, so a single agent runs them
sequentially rather than in parallel. Everything else is genuinely independent.

## Edge-case gap hunt (read-only, source-driven)

| Surface | Report |
|---|---|
| Visitor identity + privacy | `reports/gaps-identity-privacy_02-09-26.md` |
| Pixel + event ingest | `reports/gaps-pixel-ingest_02-09-26.md` |
| Billing + quotas + credit ledger | `reports/gaps-billing-quota_02-09-26.md` |
| AI layer + segments + campaigns | `reports/gaps-ai-campaigns_02-09-26.md` |
| Dashboard + public web | `reports/gaps-dashboard-web_02-09-26.md` |
| Agent traffic + gateway + connectors | `reports/gaps-agents-connectors_02-09-26.md` |

## Rules every lane ran under

- A failing test against real application source is a **finding**, not something to
  patch away. No lane may edit `apps/api/`, `apps/web/src/`, `apps/pixel/src/`, or
  `apps/extension/src/` to turn a gate green.
- Read-only git throughout — the worktree carries another program's uncommitted work.
- No lane reads any `.env*` file.
- "Environment-blocked" is not an acceptable verdict in this repo. Detect services with
  `lsof -nP -iTCP -sTCP:LISTEN | grep -E '5432|5433|6379'`, never with `which docker`
  (the Docker CLI lives at `/Applications/Docker.app/Contents/Resources/bin/docker`, off
  `PATH`). When the Docker daemon itself is down, fall back to native Homebrew
  `postgresql@16` + `redis` rather than deferring the gate.
- Flag-OFF-only evidence is vacuous: a flag-gated feature stays unproven until its
  flag-ON path executes against real infrastructure.
