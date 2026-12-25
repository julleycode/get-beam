---
name: report:cloudflare-migration-fp3-feasibility
description: "FP-3 feasibility verdict — can a Cloudflare container open a database connection to the Supabase pooler and direct host on ports 5432 and 6543"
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

# FP-3 Feasibility Verdict — container to Supabase on 5432 / 6543

**Bottom line:** VIABLE. From inside a live Cloudflare container, all four host/port combinations
accepted a TCP connection, answered the Postgres SSL request with `S`, and completed a TLS 1.3
handshake. TCP connect took 3–4 ms because the container was placed in Singapore, the same region as
the database. No credentials were used and no login was attempted, so authentication, pooler connection
limits, and network allow-lists are still untested.

## Hypothesis

A Cloudflare container can open outbound TCP to the Supabase pooler on ports 5432 and 6543 and complete
a Postgres SSLRequest handshake (server replies `S`).

## Mechanism Under Test

Outbound raw TCP from a Cloudflare Containers instance (Firecracker VM, `enableInternet = true`) to
non-HTTP ports on a third-party host, over both IPv4 (pooler) and IPv6 (direct database host), followed
by the Postgres `SSLRequest` exchange and a TLS handshake.

## Probe Family

8 — Cloudflare worker runtime (throwaway Worker + Container on `workers.dev`).

## Probe Cost Class

`needs-cf` — safety gate **met**. Throwaway resources only (`beam-probe-*`), `workers.dev` only, no
routes, no custom domains, no DNS changes, `max_instances: 2`, instance type `basic`. No production
worker touched. No credentials read or sent: the probe closes the socket straight after the TLS
handshake and never sends a Postgres `StartupMessage`. The repo `.env` was not read.

## Probe Method

Throwaway Worker `beam-probe-min` fronting container app `beam-probe-min` (stock public image
`docker.io/library/python:3.11-slim-bookworm`, probe script injected at start through an environment
variable, so no image was built). Source:
`/private/tmp/claude-501/-Users-apple-get-beam/a235ed0d-c760-4abb-a036-a209c9fbd329/scratchpad/cf-probes/container/`
(`src/index.ts`, `src/probe_app.txt`, `wrangler.jsonc`).

The container endpoint `/tcp?host=&port=` (host and port allow-listed to exactly the four targets):

1. resolves the host (`getaddrinfo`, all address families);
2. opens a TCP socket (8 s timeout);
3. sends the 8-byte Postgres SSLRequest `00 00 00 08 04 d2 16 2f` and reads one byte;
4. if the byte is `S`, wraps the socket in TLS, records version and cipher, then closes.

```
wrangler deploy                                   # from the scratch dir
curl -H "x-probe-key: <key>" "https://beam-probe-min.<subdomain>.workers.dev/c/min/main/tcp?host=aws-1-ap-southeast-1.pooler.supabase.com&port=5432"
curl ... "/c/min/main/tcp?host=aws-1-ap-southeast-1.pooler.supabase.com&port=6543"
curl ... "/c/min/main/tcp?host=db.hylcleqxlkdblibpdhhm.supabase.co&port=5432"
curl ... "/c/min/main/tcp?host=db.hylcleqxlkdblibpdhhm.supabase.co&port=6543"
curl ... "/c/min/main/tcp?host=example.com&port=5432"        # negative control (allow-list)
curl ... "/c/min/main/egress"                                 # where the container is and how it exits
```

## Evidence Captured

**1. All four targets pass** (run 2026-11-25 03:14 UTC):

| Host | Port | DNS answer | Family used | TCP connect | SSLRequest reply | TLS | Result |
|---|---|---|---|---|---|---|---|
| `aws-1-ap-southeast-1.pooler.supabase.com` | 5432 | 3 A records, no AAAA | IPv4 | 4.3 ms | `S` | TLSv1.3, `TLS_AES_256_GCM_SHA384` | ok |
| `aws-1-ap-southeast-1.pooler.supabase.com` | 6543 | 3 A records, no AAAA | IPv4 | 2.8 ms | `S` | TLSv1.3, `TLS_AES_256_GCM_SHA384` | ok |
| `db.hylcleqxlkdblibpdhhm.supabase.co` | 5432 | 1 AAAA record, **no A record** | IPv6 | 3.6 ms | `S` | TLSv1.3, `TLS_AES_256_GCM_SHA384` | ok |
| `db.hylcleqxlkdblibpdhhm.supabase.co` | 6543 | 1 AAAA record, **no A record** | IPv6 | 3.6 ms | `S` | TLSv1.3, `TLS_AES_256_GCM_SHA384` | ok |

Raw sample (pooler, 6543):

```
{'family': 'v4', 'tcp_connect_ms': 2.8, 'sslrequest_reply': 'S', 'sslrequest_ms': 4.5,
 'tls_version': 'TLSv1.3', 'tls_cipher': 'TLS_AES_256_GCM_SHA384', 'tls_ms': 10.1, 'ok': True}
```

**2. Repeatable** — three more runs against the pooler on 6543: `S` every time, TCP connect 2.6–4.3 ms,
full TLS done in 8.7–13.0 ms.

**3. The direct host is IPv6-only, and the container has IPv6.** `db.<ref>.supabase.co` returned only
an AAAA record from inside the container. The connection still worked because the container has working
IPv6 egress.

**4. Where the container ran and how it exits to the internet:**

```
"hostname": "cloudchamber", "local_v4": "10.0.0.1", "local_v6": "fd00::11",
"trace_v4": {"ip": "104.28.x.x",    "colo": "SIN", "loc": "SG"},
"trace_v6": {"ip": "2a09:bac5:…",  "colo": "SIN", "loc": "SG"}
```

The container was placed in Singapore (`SIN`), the same region as the Supabase project
(`ap-southeast-1`). Its outbound address is a shared Cloudflare address, not one reserved for this
account.

**5. Negative control** — `host=example.com` was refused by the probe's own allow-list
(`"host/port not in probe allow-list"`), confirming the probe could only reach the four intended targets.

## Verdict

VIABLE

The container reached both Supabase hosts on both ports and completed the Postgres SSL negotiation and
a TLS 1.3 handshake every time. Raw outbound TCP on database ports is not blocked.

## Resulting Design Constraint

- **What this licenses:** The design may connect from a Cloudflare container straight to Supabase over
  plain Postgres wire protocol with TLS — either the pooler (`aws-1-ap-southeast-1.pooler.supabase.com`,
  IPv4) on 5432 (session mode) or 6543 (transaction mode), or the direct host
  (`db.<ref>.supabase.co`, IPv6) on 5432. The existing `asyncpg` / SQLAlchemy connection path does not
  need an HTTP bridge, a tunnel, or Hyperdrive just to reach the database. Network round-trip to the
  database can be planned at a few milliseconds when the container lands in Singapore.
- **What this forbids:** Do not design around a fixed outbound IP address: the container exits through
  shared Cloudflare addresses, so a Supabase "allow only these IPs" network restriction cannot be used
  as the access control for this path without an extra component. Do not assume the direct host is
  reachable over IPv4 — it has no A record; anything that is IPv4-only must use the pooler hostname.
- **What remains uncertain (known-gap):**
  1. **No login was attempted.** Authentication, the pooler's tenant routing by username, and
     `sslmode=verify-full` certificate validation against Supabase's CA are untested. The TLS handshake
     ran without certificate verification.
  2. **Connection limits and pool behaviour are untested.** How many connections the container may hold
     against pooler limits, and how connections behave when a container sleeps and wakes, need a real
     credentialed test in the rehearsal environment.
  3. **Placement is not guaranteed.** One instance was observed in `SIN`. Nothing in this probe pins the
     container to Singapore; a container placed in another region would see higher database latency.
  4. **Long-lived idle connections** (minutes to hours) were not held open, so idle-timeout or
     connection-reset behaviour between Cloudflare and AWS is unknown.
  5. Whether the Supabase project has network restrictions enabled today was not checked (it would
     reject at a later stage than this probe reaches).

## Cleanup

All `beam-probe-*` Workers, container apps and images were deleted after the probe session. The
post-cleanup listing is recorded in the FP-1 verdict file in this folder
(`cloudflare-migration-fp1_FEASIBILITY_25-11-26.md`, section "Cleanup").
