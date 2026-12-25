---
name: report:cloudflare-migration-fp4-feasibility
description: "FP-4 feasibility verdict — does the caller's real IP survive the Worker to Container hop, which header carries it, and can a caller forge it"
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

# FP-4 Feasibility Verdict — real caller IP through the Worker to Container hop

**Bottom line:** VIABLE, with one sharp edge. The real caller IP reaches the container in
`CF-Connecting-IP` and `X-Real-IP`, and a caller cannot forge either one (a forged `CF-Connecting-IP`
is rejected at the edge with a 403; a forged `X-Real-IP` is overwritten). But `X-Forwarded-For` is
**entirely caller-controlled**: Cloudflare does not add it and does not append the real IP to it, so
whatever the caller sends arrives in the container unchanged. The container has no public address and
could not be reached except through the Worker.

## Hypothesis

The caller's real IP survives the Worker to Container hop in a header the container can trust, and a
client-supplied spoofed `X-Forwarded-For` / `CF-Connecting-IP` does not let a caller forge it. The
container is not reachable except through the Worker.

## Mechanism Under Test

Which request headers Cloudflare's edge sets, overwrites, strips, or passes through on a `workers.dev`
request; what a Worker forwards when it passes the original `Request` to a container through
`@cloudflare/containers` (`getContainer(...).fetch(request)`); the socket peer address the container
sees; and the container's network exposure.

## Probe Family

8 — Cloudflare worker runtime (throwaway Worker + Container on `workers.dev`).

## Probe Cost Class

`needs-cf` — safety gate **met**. Throwaway resources only (`beam-probe-*`), `workers.dev` only, no
routes, no custom domains, no DNS changes, `max_instances: 2`. No production worker touched. Spoofed
values were documentation-range addresses (`203.0.113.x`, `198.51.100.x`, `2001:db8::1`).

## Probe Method

Throwaway Worker `beam-probe-min` fronting container app `beam-probe-min`. Source:
`/private/tmp/claude-501/-Users-apple-get-beam/a235ed0d-c760-4abb-a036-a209c9fbd329/scratchpad/cf-probes/container/`.

- Container endpoint `/headers` echoes every header exactly as received (raw order, duplicates kept)
  plus the socket peer address.
- Worker endpoint `/w/headers` echoes what the Worker itself received, before any hop.
- The Worker forwards the **original** request to the container untouched, and additionally sets one
  header of its own, `x-beam-client-ip`, from the edge-provided `CF-Connecting-IP`.
- The real client IP was read separately (`curl https://1.1.1.1/cdn-cgi/trace`) and is shown below as
  `<REAL_CLIENT_V4>`.

```
curl -4 -H "x-probe-key: <key>" https://beam-probe-min.<subdomain>.workers.dev/c/min/main/headers      # A1 baseline, container view
curl -4 -H "x-probe-key: <key>" https://beam-probe-min.<subdomain>.workers.dev/w/headers               # A2 baseline, Worker view
curl ... /c/min/main/headers -H 'X-Forwarded-For: 203.0.113.7'                                         # B
curl ... /c/min/main/headers -H 'X-Real-IP: 203.0.113.8'                                               # C
curl ... /c/min/main/headers -H 'CF-Connecting-IP: 203.0.113.9'                                        # D
curl ... /c/min/main/headers -H 'True-Client-IP: 203.0.113.10' -H 'Forwarded: for=203.0.113.11' \
         -H 'x-beam-client-ip: 203.0.113.12' -H 'X-Forwarded-Proto: http' -H 'CF-IPCountry: XX'        # E
curl ... /c/min/main/headers -H 'X-Forwarded-For: 203.0.113.7, 198.51.100.1'                           # F
curl ... /c/min/main/headers -H 'CF-Connecting-IPv6: 2001:db8::1'                                      # G
curl ... /c/min/main/headers -H 'X-Forwarded-For: 203.0.113.7' -H 'X-Forwarded-For: 198.51.100.1'      # H
curl ... /c/min/main/egress                                  # container's own addresses
python3 socket connect to the container's outbound IPv4 on :8000 / :80 / :443 from the internet
wrangler containers info <beam-probe-min app id>             # network block
```

## Evidence Captured

**A1. Baseline, as seen inside the container** (no spoofing):

```
X-Real-IP:          <REAL_CLIENT_V4>
X-Forwarded-Proto:  https
CF-Connecting-IP:   <REAL_CLIENT_V4>
CF-IPCountry:       VN
CF-Visitor:         {"scheme":"https"}
x-beam-client-ip:   <REAL_CLIENT_V4>        (set by the Worker)
(no X-Forwarded-For header at all)
(peer) ['10.1.0.0', 62434]                  socket peer = internal address, same for every caller
```

The Worker view (A2) was identical for these headers — the hop into the container neither adds nor
removes any of them.

**Spoofing results, as seen inside the container:**

| Test | Caller sent | What the container received | Forgeable? |
|---|---|---|---|
| B | `X-Forwarded-For: 203.0.113.7` | `x-forwarded-for: 203.0.113.7` — unchanged, real IP **not** appended | **Yes** |
| F | `X-Forwarded-For: 203.0.113.7, 198.51.100.1` | identical string, unchanged | **Yes** |
| H | two `X-Forwarded-For` lines | both lines, unchanged | **Yes** |
| C | `X-Real-IP: 203.0.113.8` | `X-Real-IP: <REAL_CLIENT_V4>` — overwritten | No |
| D | `CF-Connecting-IP: 203.0.113.9` | request never arrived: edge replied `403 error code: 1000` | No |
| G | `CF-Connecting-IPv6: 2001:db8::1` | header stripped; `CF-Connecting-IP` still real | No |
| E | `True-Client-IP: 203.0.113.10` | `true-client-ip: 203.0.113.10` — unchanged | **Yes** |
| E | `Forwarded: for=203.0.113.11` | `forwarded: for=203.0.113.11` — unchanged | **Yes** |
| E | `X-Forwarded-Proto: http` | `X-Forwarded-Proto: https` — overwritten | No |
| E | `CF-IPCountry: XX` | `CF-IPCountry: VN` — overwritten | No |
| E | `x-beam-client-ip: 203.0.113.12` | `x-beam-client-ip: <REAL_CLIENT_V4>` — overwritten by the Worker's own `set()` | No (only because the Worker overwrites it) |

In every spoofing test that reached the container, `CF-Connecting-IP` and `X-Real-IP` still carried
the real caller IP.

**Is the container reachable except through the Worker?** No path was found.

```
wrangler containers info  ->  "network": { "assign_ipv6": "none", "assign_ipv4": "none", "mode": "private" }
container's own addresses ->  local_v4 10.0.0.1, local_v6 fd00::11   (private ranges)
direct TCP from the internet to the container's outbound IPv4:
   :8000 timeout after 6.0s      :80 timeout after 6.0s      :443 timeout after 6.0s
request to the Worker without the probe key -> 403 from the Worker; container never invoked
```

The container has no public IPv4 or IPv6 assigned, its only addresses are private, and its outbound
address (a shared Cloudflare address) does not accept inbound connections. The only way in is the
Worker's Durable Object binding.

**How this maps onto Beam's resolver** (`apps/api/services/ip_resolution.py`, read-only check):
`resolve_client_ip()` reads `CF-Connecting-IP` first when `ingest_trust_cf_connecting_ip` is on
(default `True` in `apps/api/config.py`), then falls back to the `X-Forwarded-For` hop-count logic, then
to `request.client.host`. On Cloudflare the first branch returns the real IP; the other two do not —
`X-Forwarded-For` is caller-supplied and `request.client.host` is the internal `10.1.0.0` for everyone.

## Verdict

VIABLE

The real caller IP survives the hop in two edge-controlled headers that a caller cannot forge, and the
container is private. The hypothesis fails only for `X-Forwarded-For`, which must not be used.

## Resulting Design Constraint

- **What this licenses:** The container may trust `CF-Connecting-IP` (or `X-Real-IP`) as the real caller
  IP, provided the Worker forwards the original request and the container stays private. Beam's existing
  `resolve_client_ip()` works as-is on this path with `ingest_trust_cf_connecting_ip = True`. The Worker
  may also stamp its own header (for example `x-beam-client-ip`) from `CF-Connecting-IP`; a caller-sent
  value is replaced as long as the Worker uses `headers.set()`.
- **What this forbids:** Do not derive the caller IP from `X-Forwarded-For`, `True-Client-IP`, or
  `Forwarded` on this path — all three arrive exactly as the caller wrote them. Concretely:
  `trusted_proxy_hops` must stay `0` on Cloudflare (any value of 1 or more makes the resolver read a
  caller-controlled string), and `ingest_trust_cf_connecting_ip` must not be turned off (the fallback is
  the shared internal peer `10.1.0.0`, which would collapse every caller into one rate-limit bucket).
  Do not key anything on the socket peer address. Do not have the Worker copy a caller-supplied header
  into a trusted header, and do not give the container a public address or a second entry path, since
  either one would make `CF-Connecting-IP` forgeable.
- **What remains uncertain (known-gap):**
  1. **Tested on `workers.dev` only.** The same checks must be repeated on the real custom-domain route
     on zone `getbeam.fyi`; header handling is expected to match but was not observed (no routes were
     allowed in this probe).
  2. **IPv6 callers were not tested** — the test machine had no IPv6. Whether an IPv6 caller arrives as
     an IPv6 `CF-Connecting-IP` (and whether Beam's per-IP limits should key on a /64) is open.
  3. **Other entry paths are untested:** Worker-to-Worker service bindings, another Cloudflare zone
     proxying to this one, and any request that reaches the API from Beam's own Next.js server (where
     the "caller" would be Cloudflare/Vercel infrastructure, not the visitor).
  4. A request carrying a forged `CF-Connecting-IP` got `403 error code: 1000` — a Cloudflare edge error
     page, not the probe Worker's own 403 body — so it most likely never reaches the Worker or the
     application logs. Where such rejections are visible (edge analytics) was not checked.
  5. The "not reachable except through the Worker" result rests on the platform's reported network mode
     plus three timed-out direct connections. It is not an exhaustive scan.

## Cleanup

All `beam-probe-*` Workers, container apps and images were deleted after the probe session. The
post-cleanup listing is recorded in the FP-1 verdict file in this folder
(`cloudflare-migration-fp1_FEASIBILITY_25-11-26.md`, section "Cleanup").
