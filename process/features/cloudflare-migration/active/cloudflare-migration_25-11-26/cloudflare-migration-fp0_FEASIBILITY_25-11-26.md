---
name: report:cloudflare-migration-fp0-feasibility
description: "FP-0 feasibility verdict — does the Cloudflare account owning zone getbeam.fyi have Workers Paid + Containers enabled"
slug: cloudflare-migration
date: 2026-11-25
verdict: VIABLE
originating-phase: spec
metadata:
  node_type: memory
  type: report
  feature: cloudflare-migration
  phase: spec
---

# FP-0 Feasibility Verdict — Cloudflare target runtime availability

**Bottom line:** VIABLE. The logged-in Cloudflare account can see zone `getbeam.fyi` and already runs a
live Containers application (5 instances), so the migration's target runtime (Workers + Containers) is
available today. Two things were inferred rather than read directly: the plan tier (no wrangler command
prints it) and the zone-to-account link. One surprise: the `beam-pixel` worker is **not deployed** on
this account and `pixel.getbeam.fyi` has no DNS record.

## Hypothesis

The Cloudflare account that owns zone `getbeam.fyi` has the paid Workers plan and Cloudflare Containers
enabled, so the migration's target runtime is available.

## Mechanism Under Test

Account-level entitlements on Cloudflare: Workers Paid subscription, Containers access, and the
account's ownership of zone `getbeam.fyi` — observed through read-only `wrangler` listings and public
DNS/HTTP lookups.

## Probe Family

8 — Cloudflare worker runtime (read-only account inspection variant; no `wrangler dev`, no deploy, no
throwaway worker).

## Probe Cost Class

`needs-cf` — safety gate **met**. Only read-only listing/help commands were run. Nothing was deployed,
created, deleted, or changed; no production worker was touched; no token or credential file was read;
the Cloudflare REST API was not called directly; no DNS record was modified (public `dig` lookups only).

## Probe Method

Wrangler binary: `/Users/apple/.npm-global/bin/wrangler`, run from a scratch directory (no project
config in scope). All output piped through a filter truncating 32-hex IDs to their first 6 characters.

```
wrangler --version
wrangler whoami
wrangler containers --help
wrangler containers list
wrangler containers images list
wrangler deployments list --name beam-pixel
wrangler deployments list --name beam-pixel-production
wrangler queues list
wrangler kv namespace list
wrangler r2 bucket list
wrangler browser --help
wrangler browser list
wrangler pages project list
wrangler d1 list
wrangler hyperdrive list
wrangler workflows list
wrangler email routing list
wrangler email routing settings getbeam.fyi      # read-only GET; used as a zone-visibility check
dig +short NS getbeam.fyi
dig +short pixel.getbeam.fyi
curl -sI https://getbeam.fyi/                    # response headers only
curl -sI https://pixel.getbeam.fyi/              # response headers only
```

Also read: `apps/pixel/wrangler.toml`, repo-wide search for `wrangler.toml` files and `account_id`
references, and the public Cloudflare Containers pricing page (to confirm the plan gate).

## Evidence Captured

**1. Login and accounts** — logged in via OAuth; exactly **one** account.

```
wrangler 4.105.0 (update available 4.168.0)
You are logged in with an OAuth Token
Account Name: "<login-email>'s Account" (personal default account)   Account ID: aabea8…
Token scopes include: account (read), workers (write), workers_kv (write), workers_routes (write),
  workers_scripts (write), d1 (write), pages (write), zone (read), queues (write),
  containers (write), cloudchamber (write), browser (write), secrets_store (write), pipelines (write)
```

**2. Containers — enabled and in active use**

```
wrangler containers list
ID          NAME                         STATE  LIVE INSTANCES  LAST MODIFIED
a03d335a…   beamy-operator-beamysandbox  ready  5               2026-11-24T20:06:29Z

wrangler containers images list
beamy-operator-beamysandbox  <13+ image tags in the Cloudflare managed registry>
```

No "not enabled" / "plan required" error. A container app in state `ready` with 5 live instances,
modified yesterday, is direct proof that Containers works on this account.

**3. Workers Paid — inferred, strong.** Cloudflare's Containers pricing page lists the Free plan as
`N/A` for memory, CPU and disk; included usage exists only "as part of the $5 USD per month" Workers
Paid plan. A running container app therefore implies Workers Paid is active. No wrangler command prints
the plan tier, so this was not read directly from billing.

**4. Zone `getbeam.fyi` is visible to this account**

```
wrangler email routing settings getbeam.fyi
Email Routing for getbeam.fyi:
  Enabled:  false
  Status:   unconfigured
  Created:  2026-07-29T09:22:50Z

dig +short NS getbeam.fyi      -> blakely.ns.cloudflare.com. / jermaine.ns.cloudflare.com.
curl -sI https://getbeam.fyi/  -> HTTP/2 200, server: cloudflare, cf-ray present, x-vercel-id present
```

The zone resolved by name under this login, and the login belongs to only one account, so that account
owns the zone. The apex is already proxied through Cloudflare in front of Vercel.

**5. `beam-pixel` is NOT deployed here, and `pixel.getbeam.fyi` does not resolve**

```
wrangler deployments list --name beam-pixel
  ERROR  This Worker does not exist on your account. [code: 10007]
wrangler deployments list --name beam-pixel-production
  ERROR  This Worker does not exist on your account. [code: 10007]
dig +short pixel.getbeam.fyi   -> (empty — no record)
curl -sI https://pixel.getbeam.fyi/ -> (no response)
```

`apps/pixel/wrangler.toml` declares the worker and route, but no such worker exists on the account and
the hostname has no DNS record. The config describes a deployment that is not live. No repo
`wrangler.toml` pins an `account_id`.

**6. Other products**

```
wrangler queues list          -> succeeded, no queues
wrangler kv namespace list    -> 2 namespaces (SOCIAL_BOT_STATE, STATE)
wrangler r2 bucket list       -> 2 buckets (buildtolaunch, buildtolaunch-dev)
wrangler browser list         -> "No active Browser Run sessions found."
wrangler pages project list   -> 2 projects (playimps, playimps-demo)
wrangler d1 list              -> succeeded, none
wrangler hyperdrive list      -> succeeded, none
wrangler workflows list       -> "There are no deployed Workflows in this account"
wrangler email routing list   -> "No zones found with Email Routing in this account."
```

### Product availability

| Product | Usable? | Basis | Confidence |
|---|---|---|---|
| Workers Paid | Yes | Implied by a running Containers app (Containers is `N/A` on Free) | High, inferred |
| Containers | Yes | Live app, 5 instances, images in registry | Direct |
| Queues | Yes | Listing succeeded, token has `queues (write)`; none created yet | Medium — listing success alone does not prove the plan gate |
| R2 | Yes | 2 buckets exist, so the R2 subscription is active | Direct |
| KV | Yes | 2 namespaces exist | Direct |
| Durable Objects | Yes | Containers are backed by Durable Objects; a live container app requires them | High, inferred — no direct listing command |
| Browser Rendering | Likely | `browser list` returned cleanly with no entitlement error; token has `browser (write)` | Medium — no session was created |
| Cron Triggers | Likely | Available on all Workers plans; no read-only listing command exists | Not probed |

Everything already on this account (the container app, KV namespaces, R2 buckets, Pages projects)
belongs to other projects. None of it is Beam infrastructure.

## Verdict

VIABLE

Both halves of the hypothesis hold: the account that can see zone `getbeam.fyi` has Containers working
right now, which in turn requires Workers Paid. The plan tier and the zone-ownership link are strong
inferences, not direct reads.

## Resulting Design Constraint

- **What this licenses:** The design may target Cloudflare Workers + Containers on the single account
  that the current `wrangler` login reaches (ID prefix `aabea8`), with routes on zone `getbeam.fyi`.
  It may also plan on R2, KV, Queues and Durable Objects being available, and on the wrangler OAuth
  token being able to deploy Workers, Containers, routes, KV and Queues.
- **What this forbids:** Do not treat `beam-pixel` / `pixel.getbeam.fyi` as an existing live Cloudflare
  deployment to build on or cut over from — it is not deployed and the hostname has no DNS record. Do
  not reuse or modify the unrelated resources on this account (`beamy-operator-beamysandbox`, KV
  `SOCIAL_BOT_STATE`/`STATE`, R2 `buildtolaunch*`, Pages `playimps*`); Beam needs its own named
  resources. Do not plan DNS record changes through wrangler — the token has `zone (read)` only, so DNS
  cutover needs the dashboard or a separately scoped API token.
- **What remains uncertain (known-gap):**
  1. Plan tier was inferred from Containers being live, not read from billing — confirm "Workers Paid"
     in the dashboard before committing spend assumptions.
  2. Container capacity headroom is unknown. The account already runs 5 live instances for another
     project; account-level concurrency / memory / vCPU limits were not readable, and the largest
     documented instance type is 4 vCPU / 12 GiB / 20 GB disk. Whether the FastAPI image plus Celery
     and APScheduler fits one instance type is a separate probe.
  3. Zone ownership was established by name resolution plus single-account membership, not by a direct
     zone-to-account read.
  4. Browser Rendering and Cron Triggers were not exercised; Queues was only listed.
  5. Where the pixel is actually served from today is unknown — `all-context.md` says "pixel via CDN",
     but it is not this worker.
  6. Local wrangler is 4.105.0 against 4.168.0 available; Containers tooling is moving fast and command
     behavior may differ after an upgrade.
