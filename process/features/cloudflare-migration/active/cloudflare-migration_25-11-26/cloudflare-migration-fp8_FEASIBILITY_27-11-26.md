---
name: report:cloudflare-migration-fp8-feasibility
description: "FP-8 feasibility verdict — can a Worker Cron Trigger call a named Cloudflare Container instance and hold the request open for 6 minutes; what happens at the 15-minute limit and when ticks overlap"
slug: cloudflare-migration
date: 2026-11-27
verdict: VIABLE
originating-phase: spec
metadata:
  node_type: memory
  type: report
  feature: cloudflare-migration
  phase: spec
---

# FP-8 Feasibility Verdict — Cron Trigger holding a request open to a named Container instance

**Bottom line:** VIABLE. A Worker cron tick called a fixed named container instance and held the
request open for 6 minutes, six times out of six (five awaited directly, one through
`ctx.waitUntil`), plus one 120-second run. Every one returned HTTP 200, the scheduled invocation
ended with outcome `ok`, and the container was never restarted mid-run. Three things the design must
respect:

1. **Hard ceiling at 15 minutes.** A 16-minute run was cut at 899,993 ms with outcome
   `exceededWallTime`. No error reaches the handler's code, so the "finished" record was never written.
2. **The cut does not stop the job, and it leaves the container awake.** The 16-minute job still ran
   to the end inside the container, and that container then never went to sleep (9.5 minutes observed,
   idle window 45 seconds) until it was stopped by hand.
3. **Overlapping ticks are not queued.** The next minute's tick reaches the same running container
   while the previous job is still in progress — three jobs ran side by side in one container.

## Hypothesis

A Cloudflare Worker's Cron Trigger (scheduled handler) can call a named Cloudflare Container instance
(via Durable Object binding) and keep that request open for 6 minutes until the container returns 200,
without the scheduled invocation or the container being killed.

## Mechanism Under Test

The wall-clock lifetime of a Worker scheduled invocation while it waits on one request that travels
scheduled handler → Durable Object (`@cloudflare/containers` `Container` class, addressed by a fixed
name) → container port; whether that open request keeps the container awake past its idle window
(`sleepAfter`); and whether a second tick that fires while the first is still waiting lands on the
same container.

## Probe Family

8 — Cloudflare worker runtime (throwaway Worker + Container on `workers.dev`).

## Probe Cost Class

`needs-cf` — safety gate **met**. Throwaway resources only (`beam-probe-fp8*`), `workers.dev` only, no
routes, no custom domains, no DNS changes, one container app with `max_instances: 5`, instance type
`basic`. No production worker touched; the real Beam API image was never built or run; the repo `.env`
was never read; no repo source was modified.

## Probe Method

Source and raw results:
`/private/tmp/claude-501/-Users-apple-get-beam/a235ed0d-c760-4abb-a036-a209c9fbd329/scratchpad/cf-probes/fp8/`
(`src/index.ts`, `src/probe_app.txt`, `wrangler.jsonc`, `results/dump-final.json`,
`results/tail-final.jsonl`).

**Setup — Worker `beam-probe-fp8`** (wrangler 4.105.0, `@cloudflare/containers` 0.3.7, compatibility
date 2026-10-01, cron `* * * * *`):

- **Container class `Fp8Jobs`**: stock public image `docker.io/library/python:3.11-slim-bookworm`, a
  small standard-library HTTP server injected at start, port 8000, **idle window 45 seconds**
  (deliberately far shorter than the job). The server installs a handler for the stop signal, so it
  sleeps cleanly (the FP-1 problem of a server that ignores the stop signal does not apply here).
- **Container endpoint `/job?secs=N`**: sleeps N seconds, heartbeat every 15 seconds, checks once a
  second whether the caller has hung up, returns 200 with start/end times, the container's `boot_id`
  (changes on every restart), and how many jobs were running at the same time.
- **Scheduled handler**: each tick takes at most one item from a test plan and calls
  `env.JOBS.getByName(<instance>).fetch(".../job?secs=N")`, either awaited directly or wrapped in
  `ctx.waitUntil` with the handler returning at once.
- **Three independent records**, so a killed handler cannot hide the outcome:
  1. a plain Durable Object ledger written by the handler (`tick`, `run_start`, `run_end`);
  2. the container posting its own `job_start` / `job_end` / stop-signal events back to the Worker;
  3. `wrangler tail --format json`, which reports each invocation's outcome and wall time.

**Test plan** (one item per tick; times are UTC on 2026-11-27):

```
tick 10:01:49  jobs       360 s  await       A  primary run on the fixed instance "jobs", alone
tick 10:02:49  jobs-long  960 s  await          ceiling search past the documented 15 minutes
tick 10:03:49  jobs-wu    360 s  waitUntil      handler returns at once
tick 10:04:49  jobs-ov    360 s  await          overlap 1/3 \
tick 10:05:49  jobs-ov    360 s  await          overlap 2/3  > three consecutive ticks, one instance
tick 10:06:49  jobs-ov    360 s  await          overlap 3/3 /
tick 10:08:49  jobs       360 s  await       B  second 6-minute run on "jobs" (after it had slept)
tick 10:09:49  jobs       120 s  await       C  120 s run overlapping B on "jobs"
```

Separate instance names were used for the ceiling, `waitUntil` and overlap cases so that run A stayed
isolated; all instances are the same container class and image.

**Deviation from the suggested design:** no image was built or pushed to the Cloudflare registry. The
Mac had about 360 MiB of free disk at the start (not the expected ~8 GiB), so the stock public image
was used with the app injected through the container entrypoint — the same method FP-1 Setup 1 used.
Nothing in the hypothesis depends on where the image comes from.

## Evidence Captured

**1. Six-minute runs complete — 6 of 6, plus the 120-second run**

| Run (tick) | Instance | Mode | Asked | HTTP | Handler wall time (tail) | Tail outcome | Same `boot_id` start to end | Heartbeats |
|---|---|---|---|---|---|---|---|---|
| A (10:01) | `jobs` | await | 360 s | 200 | 362,124 ms | `ok` | yes `563568f841f8` | 24 |
| 10:03 | `jobs-wu` | waitUntil | 360 s | 200 | 363,278 ms | `ok` | yes `b27fda87e21b` | 24 |
| 10:04 | `jobs-ov` | await | 360 s | 200 | 363,615 ms | `ok` | yes `03c0b4dce4da` | 24 |
| 10:05 | `jobs-ov` | await | 360 s | 200 | 361,134 ms | `ok` | yes `03c0b4dce4da` | 24 |
| 10:06 | `jobs-ov` | await | 360 s | 200 | 361,749 ms | `ok` | yes `03c0b4dce4da` | 24 |
| B (10:08) | `jobs` | await | 360 s | 200 | 363,322 ms | `ok` | yes `e2bb968a9a3c` | 24 |
| C (10:09) | `jobs` | await | 120 s | 200 | 121,551 ms | `ok` | yes `e2bb968a9a3c` | 8 |

```
run A, handler ledger:
10:01:49.548 run_start 1001-jobs-360-await
10:07:51.222 run_end   status 200, fetch_ms 361675, body {"boot_id":"563568f841f8","start":"...10:01:51.130Z",
             "end":"...10:07:51.130Z","slept_s":360,"heartbeats":24,"client_gone_at_s":null}
10:07:51.315 handler_done after_ms 362035
run A, wrangler tail:
{"outcome":"ok","wallTime":362124,"cpuTime":3,"exceptions":[]}  event {"cron":"* * * * *","scheduledTime":1795773709000}
```

- Processor time used by each 6-minute invocation: 1–3 ms. Waiting on the request costs no processor
  time, so the processor-time limit is not the constraint — the wall-clock limit is.
- `ctx.waitUntil` behaved the same as awaiting: the handler returned after 476 ms, the request stayed
  open for 362.6 s, the result was recorded, and tail reports that invocation as `ok` with a wall time
  of 363,278 ms (the invocation stays alive until the `waitUntil` promise settles).
- The 45-second idle window never interrupted a run. Each container received the stop signal exactly
  45 seconds after its **last** request ended (run A ended 10:07:51.130, stop signal 10:08:36.158) and
  exited with code 0.
- Cold start seen by the handler (request sent → job running inside the container): 1.6 s, 2.4 s,
  2.3 s, 2.3 s, 2.3 s on a sleeping instance; 0.2–0.5 s on a running one.

**2. Overlapping ticks hit the same running container at the same time**

```
10:04:52.339 job_start 1004-jobs-ov  boot 03c0b4dce4da  concurrent_at_start 1
10:05:49.765 job_start 1005-jobs-ov  boot 03c0b4dce4da  concurrent_at_start 2  others_active [1004]
10:06:50.739 job_start 1006-jobs-ov  boot 03c0b4dce4da  concurrent_at_start 3  others_active [1004,1005]
   all three: slept_s 360, HTTP 200, max_concurrent_during 3
10:09:50.156 job_start 1009-jobs-120 boot e2bb968a9a3c  concurrent_at_start 2  others_active [1008-jobs-360]
```

No queueing, no rejection, no second container: a tick that fires while an earlier job is running is
delivered straight into the same container process. Nothing on the platform side stops two ticks from
starting the same job twice.

**3. The ceiling: the scheduled invocation is cut at 15 minutes (one run)**

```
tick 10:02:49  jobs-long  960 s  await
10:02:49.955 run_start 1002-jobs-long-960-await
             (no run_end and no handler_done were ever written)
wrangler tail, scheduled invocation:
{"outcome":"exceededWallTime","wallTime":899993,"cpuTime":1,"exceptions":[],"logs":[]}
wrangler tail, the Durable Object request it was waiting on:
outcome "canceled", wallTime 898832, request http://container/job?secs=960&id=1002-jobs-long-960-await
container's own record:
10:18:52.391 job_end 1002-jobs-long-960-await  slept_s 960, heartbeats 64, client_gone_at_s null
```

- The invocation was ended at 899,993 ms — 15 minutes. Nothing was thrown into the handler: `exceptions`
  is empty and the `catch` block around the fetch never ran, so the handler had no chance to record a
  failure.
- The job inside the container was **not** stopped. It ran the full 960 seconds, saw no hang-up from
  the caller, and wrote its response without error. The result went nowhere.

**4. After that cut, the container never went back to sleep**

```
10:18:52  job ends inside container jobs-long (boot d0ca20922eae)
10:19:37  expected stop signal (45 s idle window)            -> did not arrive
10:26:05  one new 2 s request -> HTTP 200, same boot d0ca20922eae, proc_age_s 1396.1
10:26:53  expected stop signal after that request            -> did not arrive
10:28:07  /log -> boot d0ca20922eae, proc_age_s 1516.9, active {}
10:28:19  manual stop -> stop signal received 10:28:20.246, exit code 0
```

Every other container in this probe slept 45 seconds after its last request. This one stayed up for
9 minutes 28 seconds after its job ended and would have kept running (and billing) had it not been
stopped by hand; a fresh request that completed normally did not fix it.

Likely cause (inferred, not proven): the container library counts requests in flight and refuses to
sleep while the count is above zero; the count is lowered by code that runs after the container
responds. Tail shows that request handler was `canceled` before the container responded, so the count
was most likely never lowered. This reading comes from the library's current source on GitHub, not
from the installed 0.3.7 files, and it fits both observations (never slept; a later normal request did
not help).

**5. Cron behaviour**

- 27 ticks recorded, exactly 60 seconds apart, 26 `ok` and 1 `exceededWallTime`. Handler start lagged
  the scheduled time by 235–1,791 ms.
- Ticks fired at **second :49** of each minute (`scheduledTime` `10:00:49.000Z`, `10:01:49.000Z`, …),
  not at second :00.
- Turning the cron on took about 9.5 minutes (deployed 09:51:16, first tick 10:00:49). Turning it off
  took about 6.5 minutes (trigger removed 10:20:15, last tick 10:26:49).

## Verdict

VIABLE

The hypothesis held exactly as stated: a cron-triggered scheduled handler called a named container
instance, held the request open for 6 minutes, received HTTP 200, and neither the scheduled invocation
nor the container was killed — on the fixed instance `jobs` twice and on sibling instances four more
times. The 120-second fallback also passed. The boundary was found instead of being hit by accident:
15 minutes of wall-clock time.

## Resulting Design Constraint

- **What this licenses:** The design may replace APScheduler with a once-per-minute Cron Worker that
  calls a fixed named "jobs" instance of the API image and holds the request open until the job
  returns, for jobs of up to 6 minutes (tested), either awaited directly or through `ctx.waitUntil`.
  The container's idle window may be short without endangering an in-flight job. A tick may be sent
  to the container while an earlier job is still running there.
- **What this forbids:** Do not design any job whose held request can reach 15 minutes — the scheduled
  invocation is ended at 900 seconds with no error the handler can catch, so the handler cannot record
  the failure, while the job itself carries on to completion inside the container. Therefore do not
  let the Worker's response be the only record that a job finished or failed: the job ledger must be
  written from inside the container (start and finish), and a job with a start but no finish must be
  detected by a later tick, not by the tick that started it. Do not rely on the platform to prevent
  overlap or double-starts — the ledger itself must claim a job before running it and skip a job that
  is still running. Do not rely on ticks landing at second :00, or on a cron change taking effect at
  once (allow about 10 minutes each way). Do not leave a "jobs" container without a way to be stopped
  explicitly: after a 15-minute cut it stays awake and billable until something calls stop on it.
- **What remains uncertain (known-gap):**
  1. **The 15-minute cut and the stay-awake effect were each seen once.** The cut matches Cloudflare's
     documented limit; the stay-awake cause is inferred from library source, not proven, and it is
     unknown whether it would ever clear by itself (9.5 minutes observed) or whether a newer library
     version behaves differently.
  2. **Six 6-minute runs in one 30-minute session.** Reliability over days of once-a-minute ticks —
     missed ticks, late ticks, platform restarts — was not measured.
  3. **Between 6 and 15 minutes is untested.** Nothing ran between 363 and 900 seconds.
  4. **Not the real image.** A standard-library Python server stood in for FastAPI/uvicorn; the real
     API image, its start-up time, and a real job (database work, outbound calls) were not run. FP-1
     covered uvicorn for fetch-originated requests only.
  5. **A deploy in the middle of a held request was not tested** (same gap as FP-1) — a new version
     rolling out while a job is running will presumably cut it.
  6. **Cost of the always-on pattern was not measured.** A tick every 60 seconds with an idle window
     under 60 seconds makes the container sleep and cold-start (about 2.3 s here) every minute; an idle
     window over 60 seconds keeps it running all the time. Which is cheaper for the real image is open.
  7. **Concurrency was tested up to 3 jobs** in one `basic` instance doing nothing but sleeping. Real
     jobs competing for memory or database connections were not tested.
  8. **Tested on `workers.dev` only**, one account, containers placed by default scheduling.
  9. **The :49-second offset** was constant across this deployment; whether it changes between
     deployments or accounts is unknown.

## Cleanup

**Created, then deleted (account ID prefix `aabea8`):**

| Kind | Names | Status |
|---|---|---|
| Worker (`workers.dev` only, with its cron trigger and two Durable Object classes) | `beam-probe-fp8` | deleted 10:30:06 UTC |
| Container app | `beam-probe-fp8-jobs` | deleted 10:30:23 UTC (needed its own delete — removing the Worker left it behind) |
| Images in the Cloudflare registry | none — nothing was built or pushed | n/a |
| Local Docker images | none built | n/a |

No routes, custom domains, DNS records, KV, R2, Queues or secrets were created. The cron trigger was
removed first (10:20:15 UTC, last tick 10:26:49) and all five container instances were confirmed
`stopped` before the Worker was deleted.

**Post-cleanup listing (2026-11-27 10:30:35 UTC):**

```
$ wrangler containers list
  NAME                         | STATE  | LIVE INSTANCES
  beam-probe-fp7               | active | 2      <- the concurrent FP-7 probe, not touched
  beamy-operator-beamysandbox  | active | 5      <- pre-existing, unrelated, not touched

$ wrangler containers images list | grep -c beam-probe-fp8
  0
$ wrangler containers images list            (unique repository names)
  beamy-operator-beamysandbox

$ wrangler deployments list --name beam-probe-fp8   ->  This Worker does not exist on your account. [code: 10007]
$ curl https://beam-probe-fp8.<subdomain>.workers.dev/   -> http 404
$ docker images | grep -c beam-probe-fp8     -> 0
```

**Notes:**

- The only delete commands run were `wrangler delete --name beam-probe-fp8` and
  `wrangler containers delete <the application ID printed by this probe's own deploy>`.
- `beamy-operator-beamysandbox` read `ready` in the listing taken at 10:30:10 and `active` at 10:30:35.
  No probe command referenced that app or its ID.
- **Container run time used:** about 55 instance-minutes on `basic` (five instances, at most four at
  once), of which about 9.5 minutes was the `jobs-long` container that did not sleep after the
  15-minute cut.
- **Left behind on the Mac (harmless):** the probe source and raw results in the scratch directory
  named under Probe Method (about 0.7 MB), and wrangler's own log files.
