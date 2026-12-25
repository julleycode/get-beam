---
name: report:cloudflare-migration-fp2-feasibility
description: "FP-2 feasibility verdict — cold-start time of a Cloudflare container for a minimal Python 3.11 FastAPI image and the same image with Playwright Chromium bundled, against a 5-second target"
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

# FP-2 Feasibility Verdict — container cold start, with and without bundled Chromium

**Bottom line:** VIABLE for the platform's share of the budget. After an idle sleep, the first response
came back in about 2 seconds in both variants: minimal FastAPI p50 2.0 s (max 2.75 s), FastAPI plus
Chromium p50 1.8 s (max 2.3 s). Bundling Chromium made the image 8 times larger (63.5 MB to 532 MB
compressed) but did **not** slow the steady-state cold start. Three things sit outside that result:
the very first request after pushing a new image is slow (17.5 s for the Chromium image), one start out
of about 45 took 8.7 s, and these numbers are for a tiny app — the real Beam API's own start-up time comes on
top and was not measured.

## Hypothesis

A Cloudflare container answers its first request after idle/sleep within 5 seconds, for (a) a minimal
Python 3.11 FastAPI image and (b) the same image with Playwright Chromium installed
(`python:3.11-slim-bookworm` + `playwright install --with-deps chromium`, as in the repo root
`Dockerfile`).

## Mechanism Under Test

Time from a request reaching the Worker to the first byte of the container's response when the
container is not running: Cloudflare Containers VM start, image availability on the host, entrypoint
start, port readiness (`@cloudflare/containers` `Container.fetch`), for two image sizes and two instance
types, with images served from the Cloudflare managed registry.

## Probe Family

8 — Cloudflare worker runtime (throwaway Workers + Containers on `workers.dev`).

## Probe Cost Class

`needs-cf` — safety gate **met**. Throwaway resources only (`beam-probe-*`), `workers.dev` only, no
routes, no custom domains, no DNS changes, `max_instances: 2` per container app, instance types `basic`
and `standard-1`. No production worker touched. The real Beam API image was never built or run (the
probe images contain only FastAPI, uvicorn, Playwright and a ~70-line probe app); alembic was never run;
the repo `.env` was never read.

## Probe Method

Source: `/private/tmp/claude-501/-Users-apple-get-beam/a235ed0d-c760-4abb-a036-a209c9fbd329/scratchpad/cf-probes/container/fp2/`
(`Dockerfile.a`, `Dockerfile.b`, `app/main.py`, `src/index.ts`, `wrangler.jsonc`) and `.../container/fp2a/`.

**Images** (built locally for `linux/amd64`, pushed to the Cloudflare managed registry by `wrangler deploy`):

```
# Dockerfile.a  — variant (a)
FROM python:3.11-slim-bookworm
RUN pip install --no-cache-dir fastapi==0.115.0 "uvicorn[standard]==0.30.6"
COPY app/ ./app/
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

# Dockerfile.b  — variant (b) = (a) plus one layer
RUN pip install --no-cache-dir playwright==1.49.1 && playwright install --with-deps chromium
```

| Variant | Compressed (what is pushed) | Unpacked root filesystem |
|---|---|---|
| (a) minimal FastAPI | 63.5 MB | 189 MB |
| (b) FastAPI + Chromium | 532 MB | 1,497 MB (of which the Playwright browsers are 863 MB) |

**Container classes:** idle window (`sleepAfter`) 45 seconds on all of them, so a container goes to
sleep 45 s after its last request. (a) ran on `basic` (1/4 vCPU, 1 GiB) and `standard-1` (1/2 vCPU,
4 GiB); (b) ran on `standard-1`.

**How a cold start was produced and timed:**

- `idle` — wait 75 s after the last request (30 s past the idle window), then send `GET /health`. This
  is the realistic case.
- `forced` — force-destroy the container (`Container.destroy()`), wait 4 s, then send `GET /health`.
- `long idle` — one sample per variant after about 9 minutes with no requests.
- Every sample was checked to be a real cold start: the response's `seq` is 1 and its `boot_id` is new.
- Time reported is `curl`'s time-to-first-byte from a home connection in Vietnam. A warm request on the
  same path takes 0.15–0.17 s, so roughly that much of each figure is network, not start-up. The Worker
  also timed its own `container.fetch()` call (`x-probe-fetch-ms`).

```
wrangler deploy                                            # fp2/ and fp2a/
cold2.sh b-std1 cs 6 forced out.jsonl ; cold2.sh b-std1 cs 4 idle out.jsonl ; cold2.sh b-std1 cs 4 forced out.jsonl
cold3.sh a-basic cs 6 forced out.jsonl ; cold3.sh a-basic cs 4 idle out.jsonl      # same for a-std1
curl ".../c/b-std1/cs/chromium"                            # launch the bundled Chromium, load a page
```

Run window: 2026-11-25 03:41–04:04 UTC. Edge colo `HKG`; containers ran in `SIN`.

## Evidence Captured

**1. Steady-state cold starts (client time-to-first-byte)**

| Variant | Instance | Mode | n | p50 | max | min |
|---|---|---|---|---|---|---|
| (a) minimal FastAPI | basic | forced | 6 | 2.09 s | 2.75 s | 1.27 s |
| (a) minimal FastAPI | basic | idle (75 s) | 4 | 1.74 s | 2.29 s | 1.10 s |
| (a) minimal FastAPI | standard-1 | forced | 6 | 2.14 s | 2.53 s | 1.89 s |
| (a) minimal FastAPI | standard-1 | idle (75 s) | 4 | 1.15 s | 1.31 s | 1.10 s |
| **(a) all** | both | all | **20** | **1.96 s** | **2.75 s** | 1.10 s |
| (b) FastAPI + Chromium | standard-1 | forced | 10 | 1.81 s | 2.29 s | 1.53 s |
| (b) FastAPI + Chromium | standard-1 | idle (75 s) | 4 | 1.82 s | 2.26 s | 1.49 s |
| **(b) all** | standard-1 | all | **14** | **1.81 s** | **2.29 s** | 1.49 s |

Worker-side timing for (b): p50 1,658 ms, max 2,165 ms — the client figures are not inflated by the
test machine's network. Raw samples for (b), idle mode:

```
idle i=1 ttfb=2.13s worker=1967ms seq=1     idle i=3 ttfb=2.26s worker=2136ms seq=1
idle i=2 ttfb=1.49s worker=1350ms seq=1     idle i=4 ttfb=1.52s worker=1377ms seq=1
```

All 34 steady-state samples were under 5 seconds; the slowest was 2.75 s.

**2. Longer idle (about 9 minutes without requests) — one sample each**

```
(a) standard-1:  ttfb=1.88s  worker=1680ms  seq=1
(a) basic:       ttfb=1.98s  worker=1770ms  seq=1
(b) standard-1:  ttfb=2.10s  worker=1880ms  seq=1     (Chromium then launched in 1.52 s)
```

**3. Slow starts that fall outside the steady state**

| Event | Variant | Time to first byte |
|---|---|---|
| Very first request after the image was pushed and deployed | (b) Chromium, standard-1 | **17.46 s** |
| Very first request after the image was pushed and deployed | (a) minimal, basic | 4.34 s |
| Very first request after the image was pushed and deployed | (a) minimal, standard-1 | 1.87 s |
| First start of a second instance while the first instance was being restarted | (a) minimal, basic | **8.7 s** (a 120 s request took 128.7 s) |
| First start of a second instance, nothing else happening | (b) Chromium, standard-1 | 2.76 s |

So 2 of about 45 cold starts on registry images exceeded 5 seconds: the first-ever start of the large
image, and one unexplained 8.7-second start.

**4. Chromium in variant (b) is real and works**

```
GET /chromium -> {"installed":true,"version":"131.0.6778.33","title":"beam-probe","launch_and_load_s":1.37}
GET /chromium -> {"installed":true,"version":"131.0.6778.33","title":"beam-probe","launch_and_load_s":0.5}
```

Headless Chromium 131 launched and loaded a page inside the `standard-1` container in 1.4 s the first
time and 0.5 s the second.

**5. Images pulled from Docker Hub start slower (side observation)**

Before the registry images existed, the same measurement was run on a container using the stock public
image `docker.io/library/python:3.11-slim-bookworm` (a smaller image than variant (a), running a
standard-library server on `basic`): forced cold starts took 1.0, 2.7, 3.8, 3.8, 4.9 and 3.4 s (p50
3.6 s, max 4.9 s), and the first-ever start took 5.7 s. Cloudflare's image documentation states that
images pulled from Docker Hub are not cached. A smaller image starting about 1.5 s slower points at the
image source, not image size, as what matters.

## Verdict

VIABLE

Both variants answered well inside the 5-second target after idle (p50 about 2 s, worst steady-state
sample 2.75 s), and adding Chromium did not move the number. The exceptions listed above are real and
must be designed for, but they do not overturn the result.

## Resulting Design Constraint

- **What this licenses:** The design may plan on about 2 seconds (worst observed steady-state 2.75 s) of
  platform cold-start time for a container on `basic` or `standard-1`, with **no keep-warm pinger**, and
  may keep Chromium bundled in the API image without a cold-start penalty. That leaves roughly 2–3
  seconds of the 5-second budget for the API's own start-up. Chromium itself is usable inside a
  `standard-1` container.
- **What this forbids:** Do not treat "under 5 seconds" as guaranteed for every request: the first
  request after a new image is deployed can take far longer (17.5 s observed for the 532 MB image), so a
  deploy must be followed by a warm-up request before real traffic is switched over, and user-facing
  timeouts must tolerate an occasional slow start (8.7 s observed once). Do not reference Docker Hub (or
  another outside registry) images directly in the container config — push to the Cloudflare registry.
  Do not spend the remaining budget on start-up work in the container command: the repo root
  `Dockerfile` runs `alembic upgrade head` before uvicorn on every start, which would be added to every
  cold start.
- **What remains uncertain (known-gap):**
  1. **The real API's start-up time was not measured.** The probe app imports FastAPI only and is ready
     in milliseconds. The Beam API imports a large dependency set and runs on a fraction of a vCPU
     (`basic` 1/4, `standard-1` 1/2), where Python imports are slow. Whether the real app fits in the
     remaining 2–3 seconds is the open question for AC-7 and needs a rehearsal-environment measurement of
     the actual image (without the migration step in its command).
  2. **Long idle periods were barely tested** — idle gaps were 75 seconds, plus one sample per variant at
     about 9 minutes. A first request after hours of idle (overnight) may behave more like the slow
     first-ever start if the image is no longer held on a nearby host.
  3. **Small sample from one place and time:** 14–20 samples per variant over about 25 minutes, one
     client location, one container region (`SIN`). No p95/p99 can be claimed.
  4. **The 8.7-second start is unexplained.** It happened while another instance of the same app was
     being force-restarted in a loop, so it may be an artefact of the test, or a real tail.
  5. **Instance types above `standard-1` were not measured**, and (b) was measured on `standard-1` only.
  6. **Memory headroom for Chromium was not measured** — one page load on `standard-1` (4 GiB) worked;
     concurrent browser use next to the API process was not tried.
  7. Cold starts during a rollout, and with several instances starting at once under load, were not
     measured.

## Cleanup

All `beam-probe-*` Workers, container apps and images were deleted after the probe session. The
post-cleanup listing is recorded in the FP-1 verdict file in this folder
(`cloudflare-migration-fp1_FEASIBILITY_25-11-26.md`, section "Cleanup").
