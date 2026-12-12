---
name: report:cloudflare-migration-fp1-feasibility
description: "FP-1 feasibility verdict — how long a single request through a Worker to a Cloudflare container can run (120 seconds, 6 minutes) and what happens to work with no open request"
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

# FP-1 Feasibility Verdict — long requests through Worker to Container

**Bottom line:** VIABLE. A 120-second request and a 6-minute request both completed through
Worker to Container with HTTP 200 — including a 6-minute request that sent no bytes at all until the
end. No cutoff was hit up to 360 seconds; the ceiling beyond that was not searched. Two things the
design must respect: (1) work that keeps running **after** the request has returned is killed when the
container goes idle — a 150-second background job was lost; (2) a container whose main process ignores
the stop signal never goes to sleep and keeps billing.

## Hypothesis

A request through Worker to Container can run 120 seconds and complete; a 6-minute request/job can
complete (record the actual cutoff if not).

## Mechanism Under Test

Wall-clock limits on a single HTTP request that travels client → Cloudflare edge → Worker → Durable
Object (`@cloudflare/containers` `Container` class) → container port; whether an open request keeps the
container awake past its idle window (`sleepAfter`); and whether in-container work with no open request
survives that idle window.

## Probe Family

8 — Cloudflare worker runtime (throwaway Worker + Container on `workers.dev`).

## Probe Cost Class

`needs-cf` — safety gate **met**. Throwaway resources only (`beam-probe-*`), `workers.dev` only, no
routes, no custom domains, no DNS changes, `max_instances: 2` per container app, instance types `basic`
and `standard-1`. No production worker touched; the real Beam API image was never built or run; the
repo `.env` was never read.

## Probe Method

Source: `/private/tmp/claude-501/-Users-apple-get-beam/a235ed0d-c760-4abb-a036-a209c9fbd329/scratchpad/cf-probes/container/`.

Two throwaway setups were used, because the first one turned out to ignore the stop signal:

- **Setup 1 — `beam-probe-min`**: stock public image `docker.io/library/python:3.11-slim-bookworm`
  running a small standard-library HTTP server as the container's main process. Two container classes:
  idle window 10 minutes (`min`) and 45 seconds (`short`).
- **Setup 2 — `beam-probe-fp2a`**: FastAPI 0.115.0 on uvicorn 0.30.6 (same versions as the repo's
  `requirements.txt`), built from `python:3.11-slim-bookworm`, idle window 45 seconds.

Endpoints: `/sleep?s=N` (reply after N seconds; `stream=1` sends one line every 10 seconds),
`POST /job?s=N` (start an in-container background thread and return at once), `GET /job` (status).
Every response carries a `boot_id` that changes whenever the container process restarts.

```
# Setup 1 (idle window 10m unless noted)
T1  curl ".../c/min/main/sleep?s=120"                 # 120 s, silent
T2  curl ".../c/min/main/sleep?s=360"                 # 6 min, silent (no bytes until the end)
T3  curl -N ".../c/min/main/sleep?s=360&stream=1"     # 6 min, one line every 10 s
    (T1, T2, T3 ran at the same time against one container)
T6  curl ".../admin/min/cold/stop"                    # SIGTERM via Container.stop(), then re-check boot_id
T7  one request, then no traffic for 60 s / 120 s / 240 s on the 45 s-idle class, re-check boot_id

# Setup 2 (uvicorn, idle window 45 s)
R1  curl ".../c/a-basic/r/sleep?s=120"                # request longer than the idle window
R3  curl ".../c/a-std1/long/sleep?s=360"              # 6 min, silent, idle window 45 s
R2  curl -X POST ".../c/a-basic/r/job?s=150"          # start a 150 s background job, returns at once
    (no requests of any kind for 175 s)
    curl ".../c/a-basic/r/job"                        # did the job survive?
```

All requests were made with `curl` over HTTP/2 from a home connection in Vietnam (edge colo `HKG`,
container in `SIN`). Run window: 2026-11-25 03:13–03:48 UTC.

## Evidence Captured

**1. Long requests complete — no cutoff found up to 360 seconds**

| Test | Container | Idle window | Request | Result | Client-measured time |
|---|---|---|---|---|---|
| T1 | stdlib server | 10 min | 120 s, silent | HTTP 200, `slept_s: 120.0` | 120.2 s |
| T2 | stdlib server | 10 min | 360 s, silent | HTTP 200, `slept_s: 360.0` | 360.4 s |
| T3 | stdlib server | 10 min | 360 s, streamed | HTTP 200, all 36 lines arrived on time, then `done` | 360.3 s (first byte at 0.36 s) |
| R1 | uvicorn/FastAPI | **45 s** | 120 s, silent | HTTP 200, `slept_s: 120.0` | 128.7 s (includes an 8.7 s cold start) |
| R3 | uvicorn/FastAPI | **45 s** | 360 s, silent | HTTP 200, `slept_s: 360.0` | 362.3 s (includes a 2.3 s cold start) |

```
T2: {"slept_s": 360.0, "boot_id": "52c8dc673277"}   [http=200 ttfb=360.372226s total=360.377732s]
T3: tick 36 t=360.0 / done slept_s=360.00 boot_id=52c8dc673277   [http=200 ttfb=0.355742s total=360.344649s]
R3: {"slept_s":360.0,"boot_id":"6b902ad1cd7d"}      [http=200 ttfb=362.338357s total=362.339276s]
```

T2 and R3 matter most: six minutes with **zero bytes** flowing, and no proxy on the path dropped the
connection. R1 and R3 also show that **an open request keeps the container awake**: both ran far longer
than the 45-second idle window and still finished.

**2. Work with no open request does NOT survive the idle window (R2)**

```
03:44:00  POST /job?s=150 -> {"id":"af53f5f6","s":150.0,"done_at":null,"boot_id":"8edde62ba3d5"}
          (175 s with zero requests; idle window 45 s)
03:46:56  GET /job       -> {"boot_id":"a61b02cd9e6f","proc_age_s":0.1,"job":null}     x-probe-fetch-ms: 1424
```

The `boot_id` changed and the job record is gone: the container was put to sleep while the 150-second
background job was still running, and the status call started a brand-new container. The job was lost
silently — no error reached anyone.

**3. A main process that ignores the stop signal never sleeps (T6, T7 — Setup 1 only)**

```
T6  before stop:  boot_id bb85b82dafb2, proc_age_s 390.3
    stop(SIGTERM) -> {"status":"healthy"}            (8 s later: still "healthy")
    after stop:   boot_id bb85b82dafb2, proc_age_s 398.9     <- same process, never stopped
T7  45 s-idle class, fresh instance, no traffic for 60 s / 120 s / 240 s:
    boot_id e3563aff54cf every time, proc_age_s 60.4 -> 181.1 -> 421.6   <- never slept
```

The stop request (a SIGTERM, which is also what the idle timeout sends) had no effect, and the container
stayed up (and billable) until it was force-destroyed. The most likely reason: the standard-library
server ran as the container's main process and installed no handler for that signal, and a main process
without a handler ignores it. The uvicorn container in Setup 2 handles the stop signal and did go to sleep on idle
(see R2, and the idle cold-start series in the FP-2 verdict). An earlier Setup 1 result that looked like
"a background job survives the idle window" was caused by this and is discarded.

## Verdict

VIABLE

Both halves of the hypothesis held: a 120-second request and a 6-minute request completed through
Worker to Container, silent or streamed, with a short or a long idle window. No cutoff was observed, so
there is no cutoff value to record; the upper limit beyond 360 seconds is unknown.

## Resulting Design Constraint

- **What this licenses:** The design may keep long synchronous calls (the 120-second AI calls in AC-7)
  as plain request/response through Worker to Container, with no streaming or keep-alive bytes required
  up to at least 6 minutes. A job of up to 6 minutes may run inside the API container **as long as one
  request stays open for its whole duration** (for example a scheduler-triggered request that waits for
  the job to finish). The container's idle window may be short without endangering in-flight requests.
- **What this forbids:** Do not design "return immediately, finish the work in the container afterwards"
  (FastAPI background tasks, in-process schedulers such as APScheduler, in-process Celery-style workers,
  fire-and-forget threads) unless something keeps the container awake — an open request, a deliberately
  long idle window that is renewed, or a separate always-on job container. Such work is killed without
  any error when the idle window ends. Do not ship a container whose main process ignores the stop
  signal: the repo root `Dockerfile` uses a shell-form `CMD` (`alembic ... && uvicorn ...`), which makes
  a shell the main process — that form must be replaced with an exec-form command (or an init that
  forwards signals), otherwise the container may never sleep and will bill continuously.
- **What remains uncertain (known-gap):**
  1. **The real ceiling is unknown.** Nothing was tested beyond 360 seconds. Jobs longer than 6 minutes
     need their own check before the design relies on them.
  2. **Tested on `workers.dev` only**, from one client over HTTP/2. A custom-domain route on
     `getbeam.fyi`, browsers, and the Next.js server as the caller (which has its own fetch timeouts) were
     not tested.
  3. **Client disconnects were not tested.** What happens to a long request inside the container when the
     caller gives up early is unknown.
  4. **Deploys and platform restarts were not tested.** A new deploy or a host restart in the middle of a
     6-minute request will presumably cut it; the grace period given was not measured.
  5. **The shell-form `CMD` risk is inferred, not measured.** The probe showed a signal-ignoring main
     process never sleeps; it did not run the repo's actual `CMD` (the real image was deliberately never
     built). Whether the platform eventually force-kills such a container is unknown; one such
     container was still running after 14 minutes when it was force-destroyed.
  6. Each test ran once (T1–T3 concurrently). Long-request reliability under load, or over many
     repetitions, was not measured.
  7. One request (R1) paid an 8.7-second cold start — see the FP-2 verdict for cold-start figures.

## Cleanup

This section is the shared cleanup record for FP-1, FP-2, FP-3 and FP-4 (one probe session).

**Created, then deleted (all on the account with ID prefix `aabea8`):**

| Kind | Names | Status |
|---|---|---|
| Workers (`workers.dev` only) | `beam-probe-min`, `beam-probe-fp2a`, `beam-probe-fp2` | deleted |
| Container apps | `beam-probe-min`, `beam-probe-min-short`, `beam-probe-fp2a-basic`, `beam-probe-fp2a-std1`, `beam-probe-fp2-a-basic`, `beam-probe-fp2-a-std1`, `beam-probe-fp2-b-std1` | deleted |
| Images in the Cloudflare registry | `beam-probe-fp2-a-basic:6e6b7c1c`, `beam-probe-fp2-a-std1:6e6b7c1c`, `beam-probe-fp2-b-std1:d0861432` | deleted |
| Local Docker images and build cache | `beam-probe-local-a/b`, the `beam-probe-fp2-*` tags, 2.1 GB build cache | removed |

No routes, custom domains, DNS records, KV, R2, Queues or secrets were created.

**Post-cleanup listing (2026-11-25 04:04:56 UTC):**

```
$ wrangler containers list
  NAME                         | STATE        | LIVE INSTANCES
  beamy-operator-beamysandbox  | provisioning | 10            <- pre-existing, unrelated, not touched (see note)

$ wrangler containers images list | grep -c beam-probe
  0
$ wrangler containers images list            (unique repository names)
  beamy-operator-beamysandbox

$ wrangler deployments list --name beam-probe-min     ->  This Worker does not exist on your account. [code: 10007]
$ wrangler deployments list --name beam-probe-fp2a    ->  This Worker does not exist on your account. [code: 10007]
$ wrangler deployments list --name beam-probe-fp2     ->  This Worker does not exist on your account. [code: 10007]

$ curl https://beam-probe-min.<subdomain>.workers.dev/    -> http 404
$ curl https://beam-probe-fp2a.<subdomain>.workers.dev/   -> http 404
$ curl https://beam-probe-fp2.<subdomain>.workers.dev/    -> http 404

$ docker images | grep -c beam-probe     -> 0
$ docker system df                       -> Images 11 / 9.627GB, Build Cache 0B   (identical to the pre-probe reading)
```

Wrangler has no "list all Workers" command, so Worker removal is shown per name (not-found error plus a
404 on each former `workers.dev` address).

**Notes:**

- **Unrelated app changed state during the session, not by this probe.** `beamy-operator-beamysandbox`
  read `ready / 5 instances` (last modified 2026-11-24 20:06 UTC) at the start and
  `provisioning / 10 instances` (last modified 2026-11-25 04:00:18 UTC) at the end. No probe command ran
  at 04:00 UTC, and every delete in this session was selected by a name anchored on `beam-probe-`; that
  app's ID was never passed to any command.
- **Local Docker disk was returned.** The image builds grew the Docker VM's disk file on the Mac from
  10 GB to 14 GB. After removing the images, `fstrim` was run inside the VM (`colima ssh -- sudo fstrim
  -v /var/lib/docker`, 3.4 GiB trimmed) and the file is back to 10 GB.
- **Left behind on the Mac (harmless):** the probe source and raw results in the scratch directory named
  under Probe Method; wrangler's own log files; a short-lived (15-minute), now-expired registry login
  entry for `registry.cloudflare.com` that `wrangler deploy` writes on every container deploy.
- **Container run time used:** containers were running for about 36 minutes of wall-clock time across the
  session (03:13–03:31, 03:41–03:58, 04:03–04:04 UTC), on `basic` and `standard-1` instances, at most
  4 instances at once — roughly 70 instance-minutes in total. About 40 of those instance-minutes were the
  Setup 1 containers that never went to sleep on their own (finding 3 above).
