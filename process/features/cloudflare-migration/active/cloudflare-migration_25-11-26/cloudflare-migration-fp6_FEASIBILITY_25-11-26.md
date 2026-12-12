---
name: report:cloudflare-migration-fp6-feasibility
description: "FP-6 feasibility verdict — does apps/web on Next.js 15 with the current Clerk version build with @opennextjs/cloudflare and run on Cloudflare Workers (middleware, fetch-beacon, rewrites, 5-minute blog refresh, sign-in page)"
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

# FP-6 Feasibility Verdict — web on Next 15 + OpenNext on Cloudflare Workers

**Bottom line:** VIABLE, with one leg INCONCLUSIVE. `apps/web` on Next 15.5.29 with the **unchanged**
Clerk version (`@clerk/nextjs` 5.7.6) and **unchanged** React 18 packages builds with
`@opennextjs/cloudflare` 1.20.18 and ran on a real workers.dev deployment. Rewrites, middleware, the
AI-agent fetch beacon, the 5-minute blog refresh and the sign-in page's server render all worked. The
Worker is 1.82 MiB gzipped against a 10 MiB limit, and the build printed no unsupported-feature
warnings. What was **not** proven: anything that needs a real Clerk key or a real browser (the sign-in
widget actually mounting, a real session being verified, hydration, the 13 e2e specs).

Four things the plan must know that were not in the hypothesis:

1. **The blog pages are not ISR in the production configuration.** With a Clerk key set, only 3 routes
   are prerendered; every blog page renders on demand. The 5-minute refresh comes from the cached
   upstream `fetch`, not from page caching. Both mechanisms were tested and both work.
2. **The rewrites to `/beam/*.html` return 404 with the default OpenNext asset settings.** They need
   three extra asset settings in the wrangler config (below), which also make every static-file
   request a billed Worker request.
3. **Next 15 switches on a cache header that has been dead until now.** The `headers()` rule in
   `next.config.mjs` (documented there as "proven ineffective") takes effect on Next 15: anonymous
   `/blog` responses now carry `public, s-maxage=300`. Requests carrying a Clerk cookie still get
   `private, no-store`.
4. **A build without a Clerk key fails on Next 15** until a Suspense boundary is added, because the
   config flag that suppressed the error was removed.

## Hypothesis

`apps/web` upgraded to Next.js 15 (with the current Clerk version or the minimum Clerk bump Next 15
requires) builds with `@opennextjs/cloudflare` and runs on Cloudflare Workers, including: middleware
(`src/middleware.ts` + `src/lib/fetch-beacon.ts`), ISR `revalidate = 300` blog pages with an incremental
cache binding, the rewrites in `next.config.mjs` (`/` → `/beam/index.html`, `/onboarding` →
`/beam/onboarding.html`), and Clerk sign-in page rendering.

## Mechanism Under Test

- Next.js 14.2.35 → 15.5.29 upgrade of the App Router app, keeping `@clerk/nextjs` 5.7.6.
- The `@opennextjs/cloudflare` adapter: bundling the Next server and the middleware into one Worker.
- Next `beforeFiles` rewrites whose destination is a file in `public/`, resolved inside the Worker.
- Next middleware on workerd: Clerk's `clerkMiddleware`, and `ev.waitUntil()` for the fire-and-forget
  beacon POST.
- OpenNext's incremental cache on R2 plus its Durable Object revalidation queue, for both the `fetch`
  data cache (`next: { revalidate }`) and full-page ISR.
- Worker bundle size and startup time against Workers limits.

## Probe Family

8 — Cloudflare worker runtime (throwaway worker deployed to workers.dev, plus a local `wrangler dev`
preview used to iterate before deploying).

## Probe Cost Class

`needs-cf` — safety gate **met**. The user explicitly approved throwaway `beam-probe-*` resources.

- One worker (`beam-probe-web`, workers.dev only — no routes, no custom domain, no DNS) and one R2
  bucket (`beam-probe-web-cache`) were created, and both were deleted (see Cleanup).
- All build work ran in a scratch copy; the repo working tree was not modified apart from this file.
- No `.env*` file was copied. No real credential was used: the Clerk publishable key was a fabricated
  `pk_test_` value encoding the non-existent host `beam-probe-fake.clerk.accounts.dev`, and the Clerk
  secret and beacon secret were literal fake strings.
- Nothing was POSTed to the production API. The beacon was pointed at the probe worker itself.
- Production was touched only by read-only `GET`s to `https://api.getbeam.fyi/api/v1/blog/posts…`,
  made by the app's own blog fetchers during build and render.

## Probe Method

Scratch copy: `<scratchpad>/cf-probes/web/` (rsync of `apps/web` excluding `node_modules`, `.next`,
`.open-next`, `.env*`). Build environment, all fake except the public API URL:

```
NEXT_PUBLIC_API_URL=https://api.getbeam.fyi
NEXT_PUBLIC_SITE_URL=https://getbeam.fyi
NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY=pk_test_<base64 of "beam-probe-fake.clerk.accounts.dev$">
CLERK_SECRET_KEY=sk_test_FAKEPROBEKEYNOTREAL…
```

Commands, in order:

```
# 1. Upgrade
npm pkg set dependencies.next=15.5.29 devDependencies.eslint-config-next=15.5.29
npm install
npx next build                      # repeated after each fix until green (3 attempts)
npx next lint ; npx vitest run

# 2. Adapter
npm install -D @opennextjs/cloudflare@1.20.18 wrangler@latest      # wrangler 4.168.0
#   + open-next.config.ts, wrangler.jsonc, public/_headers (contents below)
npx opennextjs-cloudflare build
npx wrangler deploy --dry-run --outdir <tmp>                        # bundle size
npx opennextjs-cloudflare preview --port 8787                       # local workerd, curl checks

# 3. Deploy A — production-like (fake Clerk key set)
npx wrangler r2 bucket create beam-probe-web-cache
npx opennextjs-cloudflare deploy                                    # populates R2, deploys
npx wrangler deploy                                                 # re-deploy with BEAM_API_BASE = own URL
npx wrangler tail beam-probe-web --format json                      # observe beacon POSTs
curl …                                                              # route / header / timing checks

# 4. Deploy B — no Clerk key, so the blog pages are genuinely ISR
(unset the two Clerk vars) npx opennextjs-cloudflare build && npx opennextjs-cloudflare deploy
curl …                                                              # x-nextjs-cache across the 300 s window

# 5. Host comparison (same build, Node runtime, local only)
npx next start -p 3111

# 6. Cleanup — see Cleanup section
```

Probe-only config (not in the repo today):

```ts
// open-next.config.ts
import { defineCloudflareConfig } from "@opennextjs/cloudflare";
import r2IncrementalCache from "@opennextjs/cloudflare/overrides/incremental-cache/r2-incremental-cache";
import doQueue from "@opennextjs/cloudflare/overrides/queue/do-queue";
export default defineCloudflareConfig({ incrementalCache: r2IncrementalCache, queue: doQueue });
```

```jsonc
// wrangler.jsonc (probe values)
{
  "name": "beam-probe-web",
  "main": ".open-next/worker.js",
  "compatibility_date": "2026-11-01",
  "compatibility_flags": ["nodejs_compat", "global_fetch_strictly_public"],
  "workers_dev": true,
  "assets": {
    "directory": ".open-next/assets", "binding": "ASSETS",
    "run_worker_first": true, "html_handling": "none", "not_found_handling": "none"
  },
  "services": [{ "binding": "WORKER_SELF_REFERENCE", "service": "beam-probe-web" }],
  "r2_buckets": [{ "binding": "NEXT_INC_CACHE_R2_BUCKET", "bucket_name": "beam-probe-web-cache" }],
  "durable_objects": { "bindings": [{ "name": "NEXT_CACHE_DO_QUEUE", "class_name": "DOQueueHandler" }] },
  "migrations": [{ "tag": "v1", "new_sqlite_classes": ["DOQueueHandler"] }],
  "vars": { "CLERK_SECRET_KEY": "<fake>", "BEAM_FETCH_BEACON_SECRET": "<fake>",
            "BEAM_SITE_ID": "beam-probe-site", "BEAM_API_BASE": "<the probe worker's own URL>" }
}
```

Two probe-only routes were added to the scratch copy to make behaviour observable. They are **not**
part of the upgrade:

- `src/app/blog-probe/fetch-cache/route.ts` — a dynamic handler doing one upstream `fetch` with
  `next: { revalidate: N }`, returning the upstream timestamp. It mirrors how the blog pages get their
  refresh, with a short window.
- `src/app/api/v1/agents/fetch-beacon/route.ts` — a sink that logs the beacon body, so the middleware's
  POST could be read through `wrangler tail` instead of going to the production API.

## Upgrade change list

Full diff: `<scratchpad>/cf-probes/fp6-upgrade.diff` (351 lines, lockfile excluded).

### A. Required for Next 15 (independent of host)

| File | Change | Why |
|---|---|---|
| `package.json` | `next` 14.2.35 → 15.5.29; `eslint-config-next` 14.2.35 → 15.5.29 | The adapter's peer range is `next >=15.5.29 <16`, so 15.5.29 is the floor, not just "15". |
| `next.config.mjs` | Delete `experimental.missingSuspenseWithCSRBailout` | Removed in Next 15 — build warns "Unrecognized key". |
| `src/app/blog/[slug]/page.tsx` | `params` type → `Promise<{ slug }>`; `params.slug` → `(await params).slug` (2 sites) | Next 15 async `params`. Build fails type-check otherwise. |
| `src/app/blog/tag/[tag]/page.tsx` | Same pattern for `tag` (2 sites) | Same. |
| `src/app/pricing-overview/[t]/route.ts` | `GET` becomes `async`, `params` → `Promise<{ t }>`, `await params`, return type `Promise<Response>` | Same, for a route handler. |
| `src/app/blog/[slug]/page.tsx`, `src/app/blog/layout.tsx` | `eslint-disable-next-line @next/next/no-html-link-for-pages` above the two plain `<a href>` links | The build fails lint on these under `eslint-config-next` 15.5.29. The `<a href="/">` must stay a plain anchor: `/` is a rewrite to static HTML, and a `<Link>` would client-navigate to `app/page.tsx` instead. |
| `src/app/dashboard/layout.tsx` | Wrap `{children}` in one `<Suspense fallback={null}>` (3 render sites, 1 import) | **Conditionally required.** With a Clerk key set the build passes without it. Without a key it fails: `useSearchParams() should be wrapped in a suspense boundary at page "/dashboard/costs"`. ~14 dashboard pages call `useSearchParams()` bare. |
| `tsconfig.json` | Next rewrote it on first build: added `"target": "ES2017"`, reformatted arrays | Automatic. Commit the result. |

Not changed, and it still built and ran: `react` / `react-dom` 18.3.1, `@types/react` 18,
`@clerk/nextjs` 5.7.6 (`@clerk/backend` 1.14.1), `src/middleware.ts`, `src/lib/fetch-beacon.ts`,
`src/app/layout.tsx`. **No Clerk bump was needed.**

After the changes: `next build` green, `next lint` "No ESLint warnings or errors" (with a notice that
`next lint` is deprecated and removed in Next 16), `vitest run` 12 files / 205 tests passed.

### B. Required for Cloudflare (on top of A)

| File | Change | Why |
|---|---|---|
| `package.json` | devDependencies `@opennextjs/cloudflare@^1.20.18`, `wrangler@^4.168.0` | The adapter needs `wrangler ^4.148.0`; the machine's global wrangler is 4.105.0, too old. |
| `open-next.config.ts` (new) | R2 incremental cache + Durable Object queue | Needed for the 5-minute refresh to be shared across isolates and to revalidate. |
| `wrangler.jsonc` (new) | As shown above | Worker definition and bindings. |
| `wrangler.jsonc` → `assets` | `run_worker_first: true`, `html_handling: "none"`, `not_found_handling: "none"` | Without these `/` and `/onboarding` return **404**, and `/beam/index.html` 307-redirects to `/beam/`. The adapter refuses to build `run_worker_first` without the other two. |
| `public/_headers` (new) | `/_next/static/*` → `Cache-Control: public,max-age=31536000,immutable` | Adapter recommendation. Observed applied on the deployed worker. |
| `.gitignore` | Add `/.open-next/`, `/.wrangler/` | Build output. |

## Evidence Captured

### 1. Build

```
Attempt A (version bump only)   FAIL  lint: no-html-link-for-pages x2
Attempt B (+ config, lint)      FAIL  Type 'Params' does not satisfy the constraint 'PageProps' … 'Promise<any>'
Attempt C (+ async params)      PASS  ▲ Next.js 15.5.29 … ✓ Generating static pages (88/88)
                                      ƒ Middleware  106 kB

opennextjs-cloudflare build     PASS  ~62 s
  Next.js version : 15.5.29 / @opennextjs/cloudflare 1.20.18 / @opennextjs/aws 4.2.0
  Bundling middleware function... Building server function: default... OpenNext build complete.
  grep -i "warn|unsupported|not supported|error" on the build log -> no matches
```

The route table prints `● /blog/[slug]` with 50 paths, which reads as static generation. The prerender
manifest disagrees: with the Clerk key set there are **3** prerendered routes (`/icon.svg`,
`/robots.txt`, `/.well-known/ai-plugin.json`) and no dynamic-route entries. Built without a Clerk key
the manifest has **86** prerendered routes, 51 of them with `revalidate: 300`.

### 2. Worker size and startup

```
Total Upload: 9527.28 KiB / gzip: 1866.30 KiB     (Clerk key set)
Total Upload: 9660.25 KiB / gzip: 1881.45 KiB     (no Clerk key, + Suspense)
Worker Startup Time: 26–33 ms
Assets: 213 files
```

Workers limits apply to the gzipped size: 10 MiB on Workers Paid, 3 MiB on Free. The worker is
**1.82 MiB gzipped — about 18% of the Paid limit**, and under the Free limit too.

CPU time per request from `wrangler tail` (113 events): median 21–23 ms, max 554 ms. That is above the
Free plan's 10 ms CPU allowance, so this app needs Workers Paid regardless of bundle size.

### 3. Routes on the deployed worker (Deploy A, fake Clerk key)

```
GET /                         200  body byte-identical to public/beam/index.html      (cmp)
GET /onboarding               200  body byte-identical to public/beam/onboarding.html (cmp)
GET /beam/index.html          200  served at its exact path
GET /blog                     200  title "Blog", 60 post links
GET /blog/what-is-a-warm-lead 200  h1 "What Is a Warm Lead? Definition, Signals, Examples"
GET /blog/tag/retargeting     200
GET /blog/<unknown slug>      404
GET /sign-in                  200  robots noindex present, publishable key and clerk.browser.js tag in HTML
GET /sign-up, /pricing        200
GET /robots.txt               200  x-nextjs-cache: HIT
GET /sitemap.xml, /llms.txt, /.well-known/ai-plugin.json   200
GET /pricing-overview         307 -> /pricing-overview/<token>
GET /pricing-overview/pabc123 200
GET /_next/static/chunks/…js  200  cache-control: public,max-age=31536000,immutable
```

Before the asset settings were added (local preview): `/` → 404, `/onboarding` → 404,
`/beam/index.html` → `307 Location: /beam/`.

### 4. Middleware and Clerk

```
GET /dashboard  (curl default)        404  x-clerk-auth-reason: protect-rewrite, dev-browser-missing
GET /dashboard  (Accept: text/html,   307  location: https://beam-probe-fake.clerk.accounts.dev/v1/client/handshake?redirect_url=…
                 Sec-Fetch-Dest: document)  x-clerk-auth-status: handshake
GET /api/whatever                     404  x-clerk-auth-reason: protect-rewrite
GET /blog, /pricing, /sign-in …       200  x-clerk-auth-status: signed-out      (public routes)
```

So `clerkMiddleware` from Clerk 5.7.6 executes on workerd, the public-route matcher is honoured,
protected routes are blocked, and the handshake redirect is issued. The handshake could not complete
because the Clerk host is fake.

### 5. Fetch beacon (AC-4)

`wrangler tail`, Deploy A — the POST arrives only for AI-agent document GETs:

```
GET  /blog                        ua ChatGPT-User      -> POST /api/v1/agents/fetch-beacon seen
GET  /pricing                     ua Chrome            -> no POST
GET  /pricing-overview/pabc123    ua Perplexity-User   -> POST seen
POST /blog                        ua ChatGPT-User      -> no POST
GET  /beam/styles.css             ua ChatGPT-User      -> no POST
```

Deploy B, where the probe sink is reachable, shows the payload and the secret header:

```
PROBE_SINK {"hasSecret":true,"body":"{\"site_id\":\"beam-probe-site\",\"user_agent\":\"…ChatGPT-User/1.0…\",\"path\":\"/pricing-overview/pabc123\",\"token\":\"pabc123\"}"}
PROBE_SINK {"hasSecret":true,"body":"{\"site_id\":\"beam-probe-site\",\"user_agent\":\"Claude-User/1.0\",\"path\":\"/blog\",\"token\":null}"}
PROBE_SINK {"hasSecret":true,"body":"{\"site_id\":\"beam-probe-site\",\"user_agent\":\"ChatGPT-User/1.0\",\"path\":\"/\",\"token\":null}"}
```

`ev.waitUntil()` therefore works through the adapter, the payload shape matches `FetchBeaconPayload`,
and the token is extracted. The beacon also fires on `/`, which is served by the rewrite.

One oddity, **not** host-specific: `GET /blog?_rsc=abc` with an AI user agent fires the beacon even
though `isTopLevelDocumentPath` is meant to exclude `_rsc`. The same build on Node (`next start`)
behaves identically, so Next strips `_rsc` before middleware sees it and that guard is dead code on any
host. Real AI fetchers do not send `_rsc`, so the practical effect is nil.

### 6. Five-minute blog refresh (AC-2)

**Data cache — the mechanism production actually uses.** Probe route on the deployed worker:

```
window 10 s:  t+0 ts=…649.726   t+3 ts=…649.726   t+5 ts=…649.726      <- cached
              t+15 ts=…649.726 (stale served once)   t+18 ts=…665.047   <- refreshed
window 300 s: t+0 ts=…665.047   …   t+314 ts=…665.047 (stale once)   t+318 ts=…979.573
```

Cleanup found 220 objects under `incremental-cache/` in the R2 bucket, confirming the entries were
written to R2 and not held in isolate memory.

**Full-page ISR — only active when Clerk is not forcing the app dynamic (Deploy B).**

```
/blog/website-visitor-statistics
  +201 s  cache-control: s-maxage=191, stale-while-revalidate=2592000   x-nextjs-cache: HIT    76774 bytes
  +292 s  s-maxage=100                                                  x-nextjs-cache: HIT
  +400 s  s-maxage=2                                                    x-nextjs-cache: STALE  76774 bytes
  +405 s  s-maxage=297                                                  x-nextjs-cache: HIT    76359 bytes
/blog   +419 s STALE (193219 bytes) -> +424 s HIT s-maxage=295 (191729 bytes)
```

HIT → STALE at the 300 s mark → regenerated in the background through the Durable Object queue → HIT
with a fresh TTL and a re-rendered body. The 300 s clock starts when the cache is populated at deploy.

In both mechanisms the first request after the window still gets the old copy and the next one gets
the new copy. That is standard Next behaviour, so "visible within about five minutes" means five
minutes plus one request.

### 7. Cache headers and signed-in requests (AC-3)

```
GET /blog  no cookie                       cache-control: public, max-age=0, s-maxage=300, stale-while-revalidate=86400
                                           vary: Cookie
GET /blog  __client_uat=…                  cache-control: private, no-cache, no-store, max-age=0, must-revalidate
GET /blog  well-formed __session + uat     cache-control: private, no-cache, no-store, max-age=0, must-revalidate
GET /sign-in, /pricing, /dashboard         cache-control: private, no-cache, no-store, max-age=0, must-revalidate
```

The public header on anonymous `/blog` comes from the `headers()` rule in `next.config.mjs`. The same
build on Node also emits it, so this is a Next 15 change, not an adapter effect. Worker-rendered pages
carried no `cf-cache-status` header on workers.dev (static assets did), so nothing was edge-cached by
default.

A malformed cookie (`__session=fake.jwt.value`) returns **500** — `SyntaxError … is not valid JSON` in
the routing handler. The same build on Node returns the same 500, so this is Clerk 5.7.6 behaviour and
not a Workers regression. It was not checked against production.

### 8. Timing (single location, workers.dev, small sample)

| Request | TTFB |
|---|---|
| First request ever after deploy, `/sign-in` | 1.14 s |
| Fresh connection, next few requests | 0.13 – 1.26 s (varied; new isolates) |
| Warm, connection reused: `/`, `/sign-in`, `/pricing` | 50 – 95 ms |
| Warm, connection reused: `/blog` | 145 – 175 ms |
| Warm, connection reused: `/blog/<slug>` | 205 – 250 ms |

Indicative only: one client, one region, no load.

## Verdict

VIABLE

| Leg | Result | Basis |
|---|---|---|
| Next 15 upgrade builds with current Clerk (5.7.6), no Clerk bump | VIABLE | Green `next build`, lint, 205 unit tests |
| Builds with `@opennextjs/cloudflare`, no unsupported-feature warnings | VIABLE | Clean build log |
| Bundle within Workers size limit | VIABLE | 1.82 MiB gzip vs 10 MiB |
| Runs on Workers | VIABLE | 20+ routes correct on workers.dev |
| Rewrites `/` and `/onboarding` | VIABLE **with required asset settings** | Byte-identical bodies; 404 without the settings |
| Middleware runs, Clerk route protection | VIABLE | 404 / 307 handshake / public pass-through |
| Fetch beacon | VIABLE | POST seen with correct payload; absent for browser UA |
| 5-minute refresh via data cache on R2 | VIABLE | Cached, then refreshed, at 10 s and 300 s windows |
| Full-page ISR with R2 + queue | VIABLE (only reachable without ClerkProvider forcing dynamic) | HIT → STALE → HIT |
| Sign-in page renders | **INCONCLUSIVE** | Server render is 200 with Clerk markup; the widget loads from Clerk's servers and could not load with a fake key |
| Real Clerk session on Workers | **INCONCLUSIVE** | No real key used; token verification and handshake completion never ran |

## Resulting Design Constraint

- **What this licenses:**
  - Planning the web migration on Next 15.5.x + `@opennextjs/cloudflare` 1.20.x, keeping
    `@clerk/nextjs` 5.7.6 and React 18 for the first cut. The code change list in section A is small
    (6 source files plus `package.json` and `tsconfig.json`) and can ship on the current host first, as SPEC step 2 intends.
  - Relying on Next middleware, `clerkMiddleware`, and `ev.waitUntil()` working on Workers, and on the
    fetch beacon keeping its current payload and trigger rules.
  - Relying on an R2 incremental cache plus the Durable Object queue to deliver the 5-minute blog
    refresh, both through the `fetch` data cache (today's real mechanism) and through page-level ISR.
  - Treating Worker bundle size as a non-issue for now (about 18% of the Paid limit).
- **What this forbids:**
  - Do not ship the default OpenNext asset config. `/` and `/onboarding` 404 without
    `run_worker_first`, `html_handling: "none"` and `not_found_handling: "none"`.
  - Do not assume the blog pages are ISR in production. With the Clerk provider in the root layout they
    are rendered per request; dropping the incremental cache would send every blog view to the API.
  - Do not plan on the Free Workers plan: median CPU per request is about 2x its allowance.
  - Do not use the machine's global wrangler (4.105.0) for this app; the adapter needs 4.148 or newer.
  - Do not put a shared cache in front of `/blog` (a Cloudflare cache rule, or OpenNext's regional
    cache) without first deciding AC-3. Next 15 now emits `public, s-maxage=300` for anonymous blog
    requests, and Cloudflare's cache does not honour `Vary: Cookie`.
  - Do not treat a keyless `next build` as safe on Next 15 until the dashboard Suspense boundary is in.
- **What remains uncertain (known-gap):**
  1. **Clerk with real keys on Workers.** Widget mount, session-token verification, the JWKS fetch,
     handshake completion and sign-in/sign-out were not exercised. Needs a Clerk development-instance
     key pair on a throwaway deploy.
  2. **No browser was used.** Hydration, client navigation, the dashboard and the 13 Playwright specs
     (AC-1) are untested. Everything here is `curl` against server output.
  3. **React 19 was not tried.** The app ran on React 18 packages. Whether moving to React 19 (the
     combination Next 15 documents for the App Router) needs further code or type changes is open.
  4. **Custom-domain behaviour.** No route on `getbeam.fyi` was allowed, so zone cache rules, the
     existing Cloudflare-in-front-of-Vercel proxy, and same-zone calls from the web Worker to
     `api.getbeam.fyi` are untested. The beacon POST worked here only with the
     `global_fetch_strictly_public` flag, against the worker's own workers.dev hostname.
  5. **Cost of `run_worker_first: true`.** Every static file becomes a billed Worker request. The
     adapter also accepts a pattern list to narrow this; that form was not tested.
  6. **`@vercel/analytics`** was left in the layout and not evaluated. Its replacement is still open
     under DP-5.
  7. **Adapter choice.** Cloudflare's own current guidance recommends vinext over OpenNext for new
     Next.js projects on Workers. OpenNext was tested because the hypothesis named it; vinext was not
     tried.
  8. **Next 14 baseline was not built here**, so "new in 15" for the two lint errors and the live
     `headers()` rule rests on the repo's own comment and on Next 15 Node output, not on a side-by-side
     run.
  9. **Timing figures** are one client, one region, no load.

## Cleanup

Removed, with listings after removal:

```
wrangler delete --name beam-probe-web --force     -> Successfully deleted beam-probe-web
wrangler r2 bucket delete beam-probe-web-cache    -> Deleted bucket beam-probe-web-cache.

wrangler deployments list --name beam-probe-web   -> This Worker does not exist on your account. [code: 10007]
wrangler r2 bucket list                           -> buildtolaunch, buildtolaunch-dev          (as before)
wrangler kv namespace list                        -> SOCIAL_BOT_STATE, STATE                   (as before; none created)
curl <probe URL>/                                 -> 404
```

- The R2 bucket had to be emptied before deletion and wrangler has no object-listing command, so a
  small helper worker was deployed **under the same name** `beam-probe-web`, bound only to
  `beam-probe-web-cache`. It deleted 220 objects, reported 0 remaining, and was then deleted with the
  worker. The Durable Object namespace went with the worker.
- No KV namespace, queue, D1 database, route, custom domain or DNS record was created.
- Unrelated resources were not modified. `wrangler containers list` (read-only) shows other
  `beam-probe-fp2-*` / `beam-probe-min*` container apps; they belong to other probes and were left
  alone.
- Local: `node_modules`, `.next`, `.open-next` and `.wrangler` were removed from the scratch copy. The
  modified source, logs and diff remain under `<scratchpad>/cf-probes/` (about 6 MB).
- **Machine note:** the disk reached 100% full during the first adapter build and blocked all shell
  commands until this probe's own build cache was deleted. The volume was still at about 1.7 GiB free
  at the end. Further probes on this machine are likely to hit the same wall.
