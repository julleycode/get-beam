# Untested Edge Cases — Next.js Dashboard & Public Web

Date: 02-09-26
Surface: `apps/web/` (dashboard, public marketing, middleware, shared API client)
Mode: READ-ONLY adversarial research. No tests run, no ports bound, no `.env*` read.
Baseline read: all 13 e2e specs, `playwright.config.ts`, `middleware.ts`, `next.config.mjs`,
`lib/api.ts`, `lib/api-types.ts`, `lib/plans.ts`, `site-selector.tsx`, `use-site-role.ts`,
`public/beam/index.html`, and the dashboard pages for visitors / campaigns / outcomes /
agents / contacts / connectors / billing / settings / exports / team / layout, cross-read
against `apps/api/schemas/{visitors,sites}.py`, `apps/api/routers/dashboard.py`,
`apps/api/models/site.py`, `apps/api/services/billing.py`.

**Route coverage baseline** — every `page.goto()` target across all 13 specs:
`/`, `/blog`, `/blog/{slug}`, `/blog/tag/{tag}`, `/dashboard`, `/dashboard/agents`,
`/dashboard/agents/not-a-uuid`, `/dashboard/billing`, `/dashboard/blog/new`,
`/dashboard/connectors`, `/dashboard/drafts`, `/dashboard/feed`, `/dashboard/onboarding`,
`/dashboard/settings`, `/dashboard/social-accounts`, `/dashboard/visitors`,
`/dashboard/visitors/nonexistent-visitor-id`.

**Never visited by any spec:** `/dashboard/campaigns`, `/dashboard/segments`,
`/dashboard/outcomes`, `/dashboard/contacts`, `/dashboard/costs`, `/dashboard/team`,
`/dashboard/referrals`, `/dashboard/exports`, `/dashboard/agent-gateway`,
`/dashboard/admin/*`, `/dashboard/waitlist`, `/dashboard/changelog`,
`/dashboard/feature-board`, `/pricing`, `/pricing-overview`, `/.well-known/ai-plugin.json`,
`/llms.txt`, `/team-invite`, `/sign-in`, `/login`, `/signup`.

Ranked most-severe first.

---

## 1. The e2e harness disables Clerk entirely — zero route protection is ever exercised

**Severity: HIGH.** Blast radius: every route in the app; the `.json` middleware trap named
in the brief is *structurally untestable* in the current harness.

**Location:** `apps/web/playwright.config.ts:53` + `apps/web/src/middleware.ts:15,31-38`

```ts
// playwright.config.ts:53
command: "NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY= CLERK_SECRET_KEY= npm run dev",
```
```ts
// middleware.ts:15-38
if (process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY) {
  ...  const isPublicRoute = createRouteMatcher([...]);
  handler = clerkMiddleware(... if (!isPublicRoute(request)) auth().protect() ...);
} else {
  handler = () => NextResponse.next();   // <-- every route public
}
```

**Why it is currently untested:** the web server the whole suite runs against is launched
with the publishable key blanked, so `middleware.ts` takes the `else` branch and
`auth().protect()` is *never invoked in any test*. `isPublicRoute` — the 10-entry matcher
that is the single decision point for what the public internet can reach — has no coverage
of any kind. `dashboard.spec.ts:9` asserts `expect(page).toHaveURL(/dashboard/)`; that
assertion only passes *because* protection is off. `auth.setup.ts` authenticates via the
legacy JWT `POST /api/v1/auth/login` path, which is a different code path from the Clerk
production path.

**Concrete failing scenario:** someone adds a public agent-facing route, e.g.
`apps/web/src/app/openapi.json/route.ts` or `apps/web/src/app/agents/manifest.json/route.ts`.
The `config.matcher` skip-list at `middleware.ts:63` is `js(?!on)` — the negative lookahead
means `.json` is *not* skipped the way `.txt` and `.xml` are, so middleware runs; the path
is not under `/.well-known/`, so `isPublicRoute` returns false; `auth().protect()` fires and
the route 302s to `/sign-in`. Every crawler and agent fetcher gets an HTML sign-in page
instead of JSON. **All 13 specs stay green** because Clerk is off in the harness. (I verified
the currently-shipped `.json` route — `/.well-known/ai-plugin.json` — *is* covered by the
`"/.well-known/(.*)"` entry at `middleware.ts:27`, so the trap is closed *today*. The gap is
that nothing holds it closed.)

**The exact test that would catch it** — needs a second Playwright project that runs the web
server with Clerk *enabled* and no storage state (`storageState: { cookies: [], origins: [] }`):

```ts
// e2e/route-protection.spec.ts  — project: "clerk-signed-out"
const PUBLIC = [
  "/", "/pricing", "/blog", "/onboarding", "/login", "/sign-in",
  "/.well-known/ai-plugin.json", "/llms.txt", "/pricing-overview", "/team-invite",
];
for (const path of PUBLIC) {
  test(`public route ${path} never redirects to sign-in`, async ({ page }) => {
    const res = await page.goto(path);
    expect(res?.status(), `${path} must not 4xx/5xx`).toBeLessThan(400);
    await expect(page).not.toHaveURL(/\/sign-in/);
  });
}
test("protected dashboard redirects a signed-out visitor to sign-in", async ({ page }) => {
  await page.goto("/dashboard/visitors");
  await expect(page).toHaveURL(/\/sign-in/, { timeout: 15_000 });
});
```
For the JSON legs assert the content type, not the render — that is what actually breaks:
```ts
test("/.well-known/ai-plugin.json serves JSON, not a sign-in page", async ({ request }) => {
  const res = await request.get("/.well-known/ai-plugin.json");
  expect(res.status()).toBe(200);
  expect(res.headers()["content-type"]).toContain("json");
});
```

---

## 2. Outcomes page has no error branch — a failed fetch renders a confident `$0.00`

**Severity: HIGH.** Blast radius: the revenue-attribution surface, i.e. the numbers a
customer uses to decide whether Beam is worth paying for.

**Location:** `apps/web/src/app/dashboard/outcomes/page.tsx:98-112`, `205-206`, `238-286`

```ts
// :98   const { data: report,    isLoading: reportLoading } = useQuery({...})   // no isError
// :103  const { data: goalsData, isLoading: goalsLoading  } = useQuery({...})   // no isError
// :114  const goals  = goalsData?.goals ?? [];
// :205  const totals = report?.totals;
// :206  const hasGoals = goals.length > 0;
// :244  ) : goalsLoading || reportLoading ? (<TableSkeleton .../>)
// :246  ) : !hasGoals ? (<EmptyState title="Prove what Beam converts" .../>)
// :281  <StatTile label="Attributed revenue" value={usd(totals?.attributed_revenue_cents ?? 0)} />
```

`lib/api.ts:196-207` throws on any non-2xx, so a failure sets `isError`, leaves `data`
undefined, and clears `isLoading`. Nothing reads `isError`. The `?? 0` / `?? []` fallbacks
then present *fabricated* values as real data.

**Why it is currently untested:** no spec ever navigates to `/dashboard/outcomes` (see route
baseline above). Zero coverage of any kind.

**Concrete failing scenario, two distinct wrong renders:**
(a) `GET /outcomes/{site}/goals` 500s → `goals = []` → `hasGoals` false → the page renders
**"Prove what Beam converts — Define a conversion goal (like "visitor reached /thank-you")…"**
with a **"Create your first goal"** button, to a user who already has 12 goals.
(b) Goals succeed but `GET /outcomes/{site}/report` 500s → `totals` undefined → the four
StatTiles render **Conversions 0 / From Beam campaigns 0 / Attributed revenue $0.00 /
Organic 0**. A backend outage is displayed as a truthful business result of zero. This is the
worst failure mode in the whole surface: it is indistinguishable from "Beam produced nothing".

**The exact test that would catch it** (route-mock the failure, following the good pattern
already used in `connectors-ads-push-warning.spec.ts`):

```ts
// e2e/outcomes.spec.ts
const API = "http://localhost:8000";

test("a failed outcomes report shows an error, never a $0.00 revenue figure", async ({ page }) => {
  await page.route(`${API}/api/v1/outcomes/**/report*`, (r) =>
    r.fulfill({ status: 500, contentType: "application/json", body: '{"detail":"boom"}' }));
  await page.goto("/dashboard/outcomes");

  // ErrorBanner renders its message in a span inside .bg-red-50 (error-banner.tsx:18-20),
  // with a "Retry" button.
  await expect(page.getByRole("button", { name: "Retry" }).first())
    .toBeVisible({ timeout: 15_000 });
  // The fabricated zero must NOT be on screen. StatTile label text is exact.
  await expect(page.locator("text=Attributed revenue")).toHaveCount(0);
});

test("a failed goals fetch does not claim the site has no goals", async ({ page }) => {
  await page.route(`${API}/api/v1/outcomes/**/goals*`, (r) =>
    r.fulfill({ status: 500, contentType: "application/json", body: '{"detail":"boom"}' }));
  await page.goto("/dashboard/outcomes");
  // EmptyState renders its title as <h3 class="font-serif…"> (empty-state.tsx:35).
  await expect(page.locator("h3:has-text('Prove what Beam converts')")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Retry" }).first())
    .toBeVisible({ timeout: 15_000 });
});
```

---

## 3. Campaigns page has no error branch — a failed fetch renders "No campaigns yet"

**Severity: HIGH.** Blast radius: the campaigns tab; a user with live campaigns is told they
have none and is sent to a dead-end CTA.

**Location:** `apps/web/src/app/dashboard/campaigns/page.tsx:60-65`, `205-219`

```ts
// :60  const { data, isLoading } = useQuery({ ... });   // isError destructured nowhere
// :65  const campaigns = data?.campaigns ?? [];
// :205 ) : isLoading ? (<TableSkeleton cols={4} rows={6} />
// :209 ) : campaigns.length === 0 ? (
//        <EmptyState title="No campaigns yet"
//          description="Campaigns are auto-generated when segments are created…"
//          action={<Link href="/dashboard/segments">Go to segments</Link>} />
```

Contrast `visitors/page.tsx:759`, `segments/page.tsx:117`, and `agents/page.tsx:304`, which
all *do* have an `isError` leg rendering `<ErrorBanner>`. Campaigns and Outcomes are the two
pages that were missed; nothing enforces the pattern.

**Why it is currently untested:** no spec visits `/dashboard/campaigns`. The nearest coverage
is `social.spec.ts:32` on `/dashboard/drafts`, whose assertion is
`text=Drafts` **or** `text=No drafts` **or** `h1` `.first()` — a chain whose final term
matches any page with a heading, so even that spec cannot distinguish loaded-with-data from
empty-because-broken.

**Concrete failing scenario:** the campaigns list request 500s (or returns 401 after a Clerk
token expiry — see finding #5). `data` is undefined, `campaigns` is `[]`, `isLoading` false →
the user sees **"No campaigns yet — Campaigns are auto-generated when segments are created.
Create a segment first"** plus a **"Go to segments"** button, while 40 live campaigns sit in
the database. Following the CTA creates a duplicate segment.

**The exact test that would catch it:**
```ts
// e2e/campaigns.spec.ts
test("a failed campaigns fetch shows an error, not 'No campaigns yet'", async ({ page }) => {
  await page.route("http://localhost:8000/api/v1/campaigns/**", (r) =>
    r.fulfill({ status: 500, contentType: "application/json", body: '{"detail":"boom"}' }));
  await page.goto("/dashboard/campaigns");
  // PageHeader renders title as <h1> (page-header.tsx:23); campaigns/page.tsx:180 title="Campaigns".
  await expect(page.locator("h1:has-text('Campaigns')")).toBeVisible({ timeout: 15_000 });
  await expect(page.locator("h3:has-text('No campaigns yet')")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Retry" }).first())
    .toBeVisible({ timeout: 15_000 });
});
```

---

## 4. A site with tracking off (incl. auto-paused) renders as "No visitors yet"

**Severity: HIGH.** Blast radius: churn. This is the exact screen a re-engagement
auto-paused customer sees when they come back.

**Location:** `apps/web/src/app/dashboard/visitors/page.tsx:269-273` (site is fetched) vs
`:771-787` (empty state ignores it); `apps/api/models/site.py:60-68`;
`apps/api/schemas/sites.py` `SiteOut`; `apps/web/src/lib/api-types.ts:151-182`

The visitors page already holds the site object:
```ts
// visitors/page.tsx:269
const { data: site } = useQuery({ queryKey: ["site", siteId], queryFn: () => api.getSite(siteId), ... });
```
and reads `site?.auto_identify_enabled` (`:381,548`) and `site?.hot_alert_enabled` (`:557`).
It **never reads `site.tracking_enabled`**, so the empty state is unconditionally:
```
"No visitors yet" / "Once the pixel records a visit, visitors will show up here."
```

Two compounding facts:
- `Site.auto_paused_at` exists on the ORM (`models/site.py:68`) and its own comment says it
  is *"the ONLY thing that distinguishes an auto-pause from a MANUAL pause"* — yet it is
  **absent from `SiteOut`** and absent from the TS `Site` interface. `grep -rn auto_paused
  apps/web/src` returns nothing. The web app is structurally incapable of telling the two apart.
- `site-settings-dialog.tsx:412-423` shows the same "Paused" badge for both.

**Why it is currently untested:** `visitors.spec.ts:19` asserts
`h1:has-text('Visitor')` **or** `text=No visitors` **or** `text=anonymous` `.first()`. Both
the correct render and the wrong one satisfy that chain. No spec constructs a
`tracking_enabled: false` site.

**Concrete failing scenario:** the re-engagement sweep auto-pauses a site after 14 days of
owner inactivity (`tracking_enabled=false`, `auto_paused_at` set). The owner returns, opens
Visitors, and is told *"Once the pixel records a visit, visitors will show up here."* — which
is false; the pixel is recording nothing because Beam turned it off. They conclude the pixel
broke, re-install it, and still see nothing.

**The exact test that would catch it:**
```ts
// e2e/visitors-tracking-off.spec.ts
const API = "http://localhost:8000";
test("a tracking-disabled site says collection is paused, not 'no visitors yet'", async ({ page }) => {
  await page.route(`${API}/api/v1/sites/*`, async (route) => {
    const res  = await route.fetch();
    const body = await res.json();
    await route.fulfill({ json: { ...body, tracking_enabled: false } });
  });
  await page.route(`${API}/api/v1/visitors/*?*`, (r) =>
    r.fulfill({ json: { visitors: [], total: 0, page: 1, page_size: 50 } }));
  await page.goto("/dashboard/visitors");
  // EmptyState title is an <h3> (empty-state.tsx:35).
  await expect(page.locator("h3:has-text('No visitors yet')")).toHaveCount(0);
  await expect(page.locator("text=Tracking is paused").first())
    .toBeVisible({ timeout: 15_000 });
});
```
(The assertion names copy that does not exist yet — that is the point: the test specifies the
missing branch. Add `auto_paused_at` to `SiteOut` + the TS `Site` so the copy can also
distinguish "you paused this" from "Beam paused this for inactivity".)

---

## 5. Expired Clerk session never redirects — it errors on every page instead

**Severity: HIGH.** Blast radius: every authenticated page, in production only (the branch is
unreachable in the e2e harness, per finding #1).

**Location:** `apps/web/src/lib/api.ts:163-193`

```ts
// :164  if (res.status === 401 && !_retried && this.clerkTokenGetter) {
// :166    const fresh = await this.clerkTokenGetter();
// :167    if (fresh) { this.setClerkToken(fresh); return this.request(path, options, true); }
// :175  if (res.status === 401) {
// :177    if (!this.clerkToken) {          // <-- only redirects when there is NO clerk token
// :178      this.clearToken();
// :185      window.location.href = hasClerk ? "/sign-in" : "/login";
// :188  }
// :189  throw new Error(... "Unauthorized");
```

When Clerk *is* configured and `this.clerkToken` holds a **stale** token, the guard
`if (!this.clerkToken)` is false, so no redirect happens. If `clerkTokenGetter()` returns
`null` (session revoked, org membership removed, sign-out in another tab) or throws, control
falls straight through to `throw new Error("Unauthorized")`.

**Why it is currently untested:** `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` is blank in the harness,
so `clerkToken` is always null and only the legacy-JWT `/login` branch ever executes.
`clerk-token-sync.tsx` is never exercised.

**Concrete failing scenario:** a user leaves the dashboard open overnight; the Clerk session
is revoked server-side. On the next poll every query 401s and `getToken()` returns null. The
user is **not** sent to `/sign-in`. Instead: Visitors shows *"Couldn't load visitors:
Unauthorized"*, Agents shows *"Couldn't load agents: Unauthorized"*, and — because of findings
#2 and #3 — **Campaigns shows "No campaigns yet" and Outcomes shows "Attributed revenue
$0.00"**. The signed-out state is rendered as a business result.

**The exact test that would catch it** (runs in the Clerk-enabled project from finding #1):
```ts
// e2e/session-expiry.spec.ts
test("a 401 on a dashboard fetch lands on sign-in, not an inline error", async ({ page }) => {
  await page.goto("/dashboard/visitors");
  await expect(page.locator("h1:has-text('Visitors')")).toBeVisible({ timeout: 15_000 });
  // Now revoke: every API call 401s.
  await page.route("http://localhost:8000/api/v1/**", (r) =>
    r.fulfill({ status: 401, contentType: "application/json", body: '{"detail":"Unauthorized"}' }));
  await page.reload();
  await expect(page).toHaveURL(/\/sign-in/, { timeout: 15_000 });
  await expect(page.locator("text=Couldn't load visitors")).toHaveCount(0);
});
```

---

## 6. `useSiteRole` returns "owner" while loading — viewers see every write control on first paint

**Severity: HIGH** (UX / trust, not a security hole — the backend enforces).
Blast radius: every page that calls `useIsViewer` plus the site-settings gear.

**Location:** `apps/web/src/lib/use-site-role.ts:17-24`; `apps/web/src/components/site-selector.tsx:53`

```ts
// use-site-role.ts:17-24
const { data } = useQuery({ queryKey: ["sites"], queryFn: () => api.listSites(), staleTime: 60_000, enabled: !!siteId });
return data?.find((s) => s.site_id === siteId)?.role ?? "owner";
```

Three distinct states collapse onto `"owner"`:
1. query still in flight (`data === undefined`) — i.e. **every first paint**;
2. `listSites()` failed;
3. the site is genuinely absent from the list (deleted in another tab, or access revoked
   mid-session).

`site-selector.tsx:53` repeats the identical fallback:
`const selectedRole = sites.find(...)?.role ?? "owner";` — so the settings gear also flashes
for viewers, and **stays** rendered for a site that was deleted server-side but is still the
`localStorage` "beam.selectedSite" value.

Second, smaller defect in the same file: the doc comment claims the role is *"read off the
sites list they already load anywhere a SiteSelector is mounted (shared react-query cache, so
this adds no request in practice)"*. That is false — `site-selector.tsx:37` calls
`api.listSites().then(...)` inside a plain `useEffect`, **not** `useQuery`, so it never
populates the `["sites"]` cache. `use-site-role` therefore fires a **second, independent**
`GET /sites` on every page that uses it.

**Why it is currently untested:** no spec ever authenticates as a viewer, and no spec asserts
the absence of a control. `onboarding.spec.ts:366` ("Site settings dialog shows pixel snippet
+ cookie consent") only asserts the *presence* of the gear for the demo owner account.

**Concrete failing scenario:** a viewer opens `/dashboard/outcomes`. For the ~200–600 ms
before `listSites()` resolves, `isViewer` is `false`, so the **"Create your first goal"**
button (`outcomes/page.tsx:256-262`) and the settings gear both render. They click. The
backend 404s. They get a bare failure with no explanation that they are read-only. The same
window exposes Identify / Delete / Push controls on the visitors, campaigns, and connectors
pages.

**The exact test that would catch it:**
```ts
// e2e/viewer-role.spec.ts
const API = "http://localhost:8000";
test("a viewer never sees a write CTA, not even before the sites list resolves", async ({ page }) => {
  await page.route(`${API}/api/v1/sites`, async (route) => {
    const res  = await route.fetch();
    const body = await res.json();
    await new Promise((r) => setTimeout(r, 1500));           // hold the response open
    await route.fulfill({ json: body.map((s: any) => ({ ...s, role: "viewer" })) });
  });
  await page.goto("/dashboard/outcomes");
  // Assert absence DURING the in-flight window — no networkidle wait first.
  await expect(page.getByRole("button", { name: "Create your first goal" }))
    .toHaveCount(0);
  await page.waitForLoadState("networkidle");
  await expect(page.getByRole("button", { name: "Create your first goal" }))
    .toHaveCount(0);
});
```
Correct fix the test drives: return `TeamRole | undefined` (or an explicit `isLoading`) and
render write CTAs only on a *confirmed* non-viewer role — fail closed, not open.

---

## 7. `getDashboardOverview` TS type drops `outcomes` — the Overview re-fetches it N times

**Severity: MEDIUM-HIGH.** Blast radius: Overview page latency for every multi-site user;
the exact fan-out the endpoint was built to eliminate.

**Location:** `apps/api/routers/dashboard.py:46-54` vs `apps/web/src/lib/api.ts:355-359`;
consumer at `apps/web/src/app/dashboard/page.tsx:105-110`

```python
# dashboard.py:46-54
class DashboardOverview(BaseModel):
    sites: list[SiteOut]
    stats: dict[str, VisitorStatsResponse]
    outcomes: dict[str, SiteOutcomeSummary] = {}    # conversions_30d + attributed_revenue_cents_30d
```
```ts
// api.ts:356 — outcomes is missing from the declared shape
return this.request<{ sites: Site[]; stats: Record<string, SiteStats> }>("/api/v1/dashboard/overview");
```
```ts
// dashboard/page.tsx:105-110 — per-site card, therefore once PER SITE
const { data: outcomeReport } = useQuery({
  queryKey: ["outcomes-report", site.site_id, 30],
  queryFn: () => api.getOutcomesReport(site.site_id, 30),
});
```

The backend already ships the 30-day conversion + revenue rollup in the single overview
round-trip. Because the TS return type omits `outcomes`, TypeScript makes it *unreachable*
(`overview.outcomes` is a compile error under `strict`), so each site card independently
fires `GET /outcomes/{site}/report?days=30`. The endpoint's own docstring
(`api.ts:350-352`, `dashboard.py:1-7`) states its whole purpose is *"Collapses the old
listSites + N×getVisitorStats fan-out — matters most for clients far from the US origin."*
The fan-out was reintroduced through a type omission.

**Why it is currently untested:** `dashboard.spec.ts` makes three assertions, all of the
`body` `not.toBeEmpty()` / `.or(...)` `.first()` shape. Nothing counts requests.

**Concrete failing scenario:** a Pro user with 3 sites loads `/dashboard`. Instead of 1
request they issue 1 + 3 = 4, each a full outcomes aggregation. From a high-latency region
(the documented motivation for the endpoint) that is 3 extra sequential-ish round-trips of
pure waste on the most-visited page in the product.

**The exact test that would catch it:**
```ts
// e2e/dashboard-overview-fanout.spec.ts
test("Overview does not re-fetch per-site outcomes the overview already returned", async ({ page }) => {
  const outcomeCalls: string[] = [];
  page.on("request", (r) => {
    if (/\/api\/v1\/outcomes\/.*\/report/.test(r.url())) outcomeCalls.push(r.url());
  });
  await page.goto("/dashboard");
  // PageHeader h1 on the Overview; wait on a real element, never a bare timeout.
  await expect(page.locator("h1").first()).toBeVisible({ timeout: 15_000 });
  await page.waitForLoadState("networkidle");
  expect(outcomeCalls, `overview must not fan out: ${outcomeCalls.join(", ")}`).toHaveLength(0);
});
```

---

## 8. `SiteStats` TS type is missing `candidates` — the identity-honesty count is unreachable

**Severity: MEDIUM.** Blast radius: the identity funnel numbers on Overview and in the
sidebar nav-gating logic.

**Location:** `apps/api/schemas/visitors.py:135-152` (`VisitorStatsResponse`) vs
`apps/web/src/lib/api-types.ts:937-948` (`SiteStats`)

Backend sends, TS declares neither:
- `candidates: int = 0` — documented as *"unconfirmed graph matches awaiting human
  confirm/reject. Reported separately — never folded into `identified`."*
- `identify_is_byok: bool`

This is precisely the `confidence_score`-on-the-wrong-schema-class failure mode named in the
brief, inverted: the field exists on the wire and is invisible to the client. The whole point
of `candidates` is that it must be *shown separately* from `identified`; a type that omits it
guarantees it never is. There is no place in the dashboard where a user can see "N visitors
are awaiting your confirm".

**Why it is currently untested:** nothing asserts the numeric content of any stat tile. The
closest is `dashboard.spec.ts:42-56`, which passes if the literal string `Visitors` **or**
`Pageviews` **or** `Sessions` **or** `No data` **or** `Add site` is visible anywhere.

**Concrete failing scenario:** a site has 4 confirmed identities and 31 candidates. The
Overview stat reads "4 identified"; the sidebar's `hasEnriched` gate
(`layout.tsx:507`) is computed only from `s.enriched`. The user has 31 people one click from
being confirmed and no surface tells them. Worse, a future backend rename of `enriched` would
silently dim Segments and Campaigns (see finding #9) with no test failure.

**The exact test that would catch it** — this one belongs at the type layer, not in Playwright.
A `tsc`-level contract test is the cheap durable guard:
```ts
// apps/web/src/lib/__contract__/site-stats.contract.ts   (compile-only, no runtime)
import type { SiteStats } from "@/lib/api-types";
// Mirror of apps/api/schemas/visitors.py::VisitorStatsResponse. Update BOTH together.
type WireVisitorStats = {
  total_visitors: number; identified: number; candidates: number; enriched: number;
  could_enrich_more: number; enriched_unsegmented: number; eligible_for_resolution: number;
  identify_used_today: number; identify_daily_limit: number | null; identify_is_byok: boolean;
};
// Fails to compile while SiteStats is missing a field the wire actually sends.
const _assert: SiteStats = {} as WireVisitorStats;
```
Plus a Playwright leg once the field is surfaced:
```ts
test("candidates are shown separately from identified", async ({ page }) => {
  await page.route("http://localhost:8000/api/v1/dashboard/overview", async (route) => {
    const body = await (await route.fetch()).json();
    const first = Object.keys(body.stats)[0];
    body.stats[first] = { ...body.stats[first], identified: 4, candidates: 31 };
    await route.fulfill({ json: body });
  });
  await page.goto("/dashboard");
  await expect(page.locator("text=31").first()).toBeVisible({ timeout: 15_000 });
});
```

---

## 9. Sidebar nav-dimming can dim every tab on a stats-shape change, silently

**Severity: MEDIUM.** Blast radius: the entire navigation. Whole feature, zero coverage.

**Location:** `apps/web/src/app/dashboard/layout.tsx:505-531`

```ts
const stats        = Object.values(overview?.stats ?? {});
const hasVisitors  = stats.some((s) => s.total_visitors > 0);
const hasEnriched  = stats.some((s) => s.enriched > 0);
const hasSocial    = (social?.length ?? 0) > 0;
if (overview) {
  if (!hasVisitors) { dimMap["/dashboard/visitors"] = …; dimMap["/dashboard/agents"] = …; dimMap["/dashboard/outcomes"] = …; }
  if (!hasEnriched) { dimMap["/dashboard/segments"] = …; dimMap["/dashboard/campaigns"] = …; }
}
if (social && !hasSocial) { dimMap["/dashboard/feed"] = …; dimMap["/dashboard/drafts"] = …; }
```

Every predicate is a truthiness check on a field name. `undefined > 0` is `false`, so any
rename or reshape of `total_visitors` / `enriched` in `VisitorStatsResponse` turns *every*
gated tab grey for *every* user — silently, with no error and no failing test. The `overview`
query has no `isError` handling either; a failed fetch leaves `overview` undefined, which
happens to fail *safe* (nothing dims), but that is luck, not design.

**Why it is currently untested:** `dashboard.spec.ts:31-35` asserts only that
`a[href*="visitors"], nav >> text=Visitors` `.first()` is *visible*. Dimmed tabs are still
visible. No spec reads the dim class or the explanatory tooltip.

**Concrete failing scenario:** the backend adds a `humans_total` field and deprecates
`total_visitors` (or the stats dict is keyed differently after a multi-tenant change). Every
user's Visitors / Agents / Outcomes / Segments / Campaigns tabs render greyed with
*"Install the pixel and get your first visitor to use this"* — including customers with
100k visitors. All 13 specs pass.

**The exact test that would catch it:** read the real dim markup from `layout.tsx` before
writing the selector (I did not read the nav-item component that consumes `dimMap`, so pin
the selector to that file, not to a guessed class):
```ts
// e2e/nav-gating.spec.ts
test("a site with visitors does not dim the Visitors tab", async ({ page }) => {
  await page.route("http://localhost:8000/api/v1/dashboard/overview", async (route) => {
    const body = await (await route.fetch()).json();
    const sid  = body.sites[0]?.site_id ?? "e2e-site";
    body.stats = { [sid]: { ...(body.stats[sid] ?? {}), total_visitors: 1234, enriched: 12 } };
    await route.fulfill({ json: body });
  });
  await page.goto("/dashboard");
  const visitorsLink = page.locator('nav a[href="/dashboard/visitors"]').first();
  await expect(visitorsLink).toBeVisible({ timeout: 15_000 });
  await expect(visitorsLink).not.toHaveAttribute(
    "title", /Install the pixel and get your first visitor/);
});
```
**UNVERIFIED:** I did not confirm the dim reason is surfaced via a `title` attribute — the
consumer of `dimMap` is further down `layout.tsx` than I read. Confirm the attribute name in
the nav-item render before committing this selector (Playwright rule 4).

---

## 10. Agents flag-off vs no-traffic empty state: two different messages, neither asserted

**Severity: MEDIUM.** Blast radius: the Agents tab's only diagnostic signal.

**Location:** `apps/web/src/app/dashboard/agents/page.tsx:313-328`

```tsx
<EmptyState icon={Bot} title="No agent visits yet"
  description={ stats?.detection_enabled === false
    ? "Agent detection must be enabled on the backend (AGENT_DETECTION_ENABLED) before visits…"
    : "No agent visits yet — once AI agents like GPTBot or ClaudeBot fetch your pages…" } />
```

Note the strict `=== false`: when the stats query is still loading, has errored
(`agents/page.tsx:63-69` returns `null` on `isError`), or the backend omits the optional
`detection_enabled` field (`api-types.ts:550` marks it `?`), `stats?.detection_enabled` is
`undefined` and the **"just wait for traffic"** copy renders even though detection is off.

**Why it is currently untested:** `agents.spec.ts:16-24` asserts
`h1:has-text('Agents')` **or** `text=No agent visits` **or** `text=Select a site` `.first()`.
The `h1` term alone satisfies the assertion on every render, so *neither* branch is pinned.
Swapping the two descriptions, or deleting the ternary entirely, keeps the spec green.

**Concrete failing scenario:** `agent_detection_enabled` is OFF in production (per the
context docs, it is). The stats request is slow or 500s. The site owner sees *"once AI agents
like GPTBot or ClaudeBot fetch your pages they'll appear here"* and waits weeks for data that
will never arrive, because nothing is being recorded.

**The exact test that would catch it:**
```ts
// e2e/agents-empty-state.spec.ts
const API = "http://localhost:8000";
async function stub(page, detection_enabled: boolean | undefined) {
  await page.route(`${API}/api/v1/agents/*/stats`, (r) =>
    r.fulfill({ json: { total_visits: 0, distinct_vendors: 0, by_vendor: {}, ...(detection_enabled === undefined ? {} : { detection_enabled }) } }));
  await page.route(`${API}/api/v1/agents/*?*`, (r) =>
    r.fulfill({ json: { agents: [], total: 0, page: 1, page_size: 50 } }));
}
test("detection OFF says the flag is off", async ({ page }) => {
  await stub(page, false);
  await page.goto("/dashboard/agents");
  await expect(page.locator("text=AGENT_DETECTION_ENABLED").first())
    .toBeVisible({ timeout: 15_000 });
});
test("stats missing must not claim detection is on", async ({ page }) => {
  await stub(page, undefined);   // field absent — the === false hole
  await page.goto("/dashboard/agents");
  await expect(page.locator("text=once AI agents like GPTBot")).toHaveCount(0);
});
```

---

## 11. Plan copy is duplicated in three hand-maintained places and already differs

**Severity: MEDIUM.** Blast radius: what the company promises for $19 and $49.

**Locations:**
- `apps/web/src/lib/plans.ts:18-55` — drives **Billing** (`billing/page.tsx:30,314`), the
  sidebar plan badge (`layout.tsx:31`), and the **upgrade modal** (`upgrade-modal.tsx:14`).
- `apps/web/src/app/pricing/page.tsx:17-64` — a **second, duplicated `PLANS` const**. It does
  not import `@/lib/plans`.
- `apps/web/public/beam/index.html:36-38` (JSON-LD `Offer`s) and `:1037-1071` (visible cards)
  — hand-maintained static HTML.
- Backend truth: `apps/api/services/billing.py:15-44`.

**Prices and limits agree today.** Verified line by line:
`$0 / $19 / $49` monthly across all three TS/HTML surfaces; `10 / 50 / unlimited` identified
visitors matches `PLAN_LIMITS` (`billing.py:15-19`); `1 / 3 / unlimited` websites matches
`PLAN_SITE_LIMITS` (`:26-30`); `5 team seats` on Max matches `PLAN_SEAT_LIMITS` (`:40-44`).

**The feature lists have already drifted:**

| Plan | `pricing/page.tsx` (public) | `lib/plans.ts` (in-app Billing + upgrade modal) |
|---|---|---|
| Free | …+ **"1 website"**, **"Email support"** | both **missing** |
| Pro | **"Everything in Free"**, Priority support, 3 websites | **missing "Everything in Free"** |
| Max | Everything in Pro, 5 team seats, API access, **"Unlimited websites"** | **missing "Unlimited websites"** |

Yearly pricing ($15 / $39) exists only in the two TS files; the static homepage advertises
monthly only, and its JSON-LD `Offer`s carry no `priceSpecification`/billing period.

**Why it is currently untested:** no spec visits `/pricing`. `blog.spec.ts` is the only spec
that touches public marketing, and it never reads `/`. Nothing compares any of the three
sources to each other or to `billing.py`.

**Concrete failing scenario:** a user on Pro opens the in-app upgrade modal (fed by
`nextPaidPlans` → `lib/plans.ts`) and sees Max described as *"Everything in Pro, 5 team seats,
API access"*. They upgrade expecting the 3-site cap to persist, because the modal never
mentions websites. Meanwhile `/pricing` sells Max as *"Unlimited websites"*. Two different
promises, same $49, same session.

**The exact test that would catch it** — this is a unit/contract check, not a browser test;
Playwright is the wrong tool for a constant comparison:
```ts
// apps/web/src/lib/__tests__/plan-copy-parity.test.ts   (vitest)
import { PLANS as APP_PLANS } from "@/lib/plans";
import { readFileSync } from "node:fs";

// Single source of truth: delete the duplicate const in pricing/page.tsx and import
// @/lib/plans there. Until then, assert parity so drift is loud.
test("static marketing HTML prices match lib/plans.ts", () => {
  const html = readFileSync("public/beam/index.html", "utf8");
  for (const p of APP_PLANS) {
    expect(html, `${p.name} monthly price drifted`).toContain(`$${p.monthly}<span>/mo</span>`);
    expect(html).toContain(`"name": "${p.name}", "price": "${p.monthly}"`);
  }
});
test("plan limits match the backend PLAN_LIMITS / PLAN_SITE_LIMITS", () => {
  // billing.py: free 10 / pro 50 / max None; sites 1 / 3 / None
  expect(APP_PLANS.find((p) => p.id === "pro")!.limit).toBe("50 identified visitors/mo");
  expect(APP_PLANS.find((p) => p.id === "free")!.limit).toBe("10 identified visitors/mo");
});
```

---

## 12. Two consent toggles exist in the API with no web surface at all

**Severity: MEDIUM** (compliance/product, not a render bug). Blast radius: the identity co-op
and campaign-benchmark consent basis.

**Location:** `apps/api/schemas/sites.py` `SiteOut.contribution_enabled`,
`SiteOut.benchmark_contribution_enabled`, `SiteUpdate.contribution_enabled` +
`SiteUpdate.terms_version`, `SiteUpdate.benchmark_contribution_enabled`; absent from
`apps/web/src/lib/api-types.ts:151-182` (`Site`) and from `site-settings-dialog.tsx`.

`grep -rn 'contribution_enabled|benchmark_contribution|terms_version' apps/web/src` returns
**nothing**. `SiteUpdate` documents that setting `contribution_enabled: true` *"REQUIRES
`terms_version` to be the currently-pinned `settings.coop_terms_version` (E4); the router
422s otherwise and writes the AC-10 acceptance row in the same transaction."* There is no UI
that can present those terms, so there is no path by which a site owner can grant that
consent — and no path to revoke it either.

**Why it is currently untested:** there is nothing to test. `onboarding.spec.ts:366` covers
the site-settings dialog's pixel snippet and cookie-consent controls only.

**Concrete failing scenario:** the co-op Phase 2b spend wiring goes live gated on
`contribution_enabled`. Every site is stuck at the default `false` because the dashboard
cannot set it, so the ledger never accrues — and the failure is invisible (no error, just
zero credit). Conversely if the flag were ever defaulted true server-side, owners would have
no revoke control.

**Fix + test:** add both booleans to the TS `Site` interface, add a consent section to
`site-settings-dialog.tsx` that renders the pinned terms text and posts
`{ contribution_enabled: true, terms_version }`, then:
```ts
test("co-op opt-in requires accepting the pinned terms", async ({ page }) => {
  await page.goto("/dashboard");
  await page.getByRole("button", { name: /site settings/i }).first().click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible({ timeout: 15_000 });
  await expect(dialog.locator("text=Identity co-op")).toBeVisible({ timeout: 15_000 });
  // Opting in must not be possible without the terms checkbox.
  await expect(dialog.getByRole("button", { name: "Join the co-op" })).toBeDisabled();
});
```
**UNVERIFIED:** the site-settings gear's accessible name — `site-selector.tsx:74` renders
`<SiteSettingsDialog siteId={value} />` and I did not read that component's trigger markup.
Read `site-settings-dialog.tsx` lines 1-100 for the real trigger before finalising the selector.

---

## 13. `VisitorDetail` omits `resolution_provider` — the UI shows attempts but never the winner

**Severity: MEDIUM.** Blast radius: the resolution-observability panel on the visitor detail
page — the surface built specifically to answer "why is this visitor still anonymous?".

**Location:** `apps/api/schemas/visitors.py` `VisitorDetailOut.resolution_provider: str | None`
and `.auto_draft_count: int | None` vs `apps/web/src/lib/api-types.ts:395-443`
(`VisitorDetail`).

`grep -rn 'resolution_provider\b|auto_draft_count' apps/web/src` returns **nothing** — the
web app has `resolution_providers_tried` (plural, the attempt list) and `outage_providers`,
but not the singular `resolution_provider` that records which provider actually succeeded.
The schema comments go out of their way to warn that attempts and outages must stay visually
distinct because *"conflating them is the exact confusion this data exists to prevent"* — and
then the one unambiguous field, the winner, is dropped.

**Why it is currently untested:** `visitors.spec.ts:39-47` is the only detail-page coverage and
it visits `/dashboard/visitors/nonexistent-visitor-id`, asserting only that `body` is not empty
and `textContent` is truthy. No spec loads a *real* visitor detail page.

**Concrete failing scenario:** a visitor was identified by Hunter (company-level guess) rather
than the person graph. The detail panel lists `resolution_providers_tried: ["rb2b",
"leadpipe", "hunter"]` with no indication which one produced the identity, so the operator
cannot tell whether this is a real person or an arbitrary employee from the IP→company
domain — the exact distinction `identity_level` exists for. Cost attribution on
`/dashboard/costs` is likewise unlinkable to the outcome.

**The exact test that would catch it:**
```ts
// e2e/visitor-detail.spec.ts
const API = "http://localhost:8000";
test("the detail page names the provider that actually resolved the visitor", async ({ page }) => {
  await page.route(`${API}/api/v1/visitors/*/*`, async (route) => {
    const res  = await route.fetch();
    const body = await res.json();
    await route.fulfill({ json: {
      ...body, identity_status: "identified", identity_level: "company",
      resolution_provider: "hunter",
      resolution_providers_tried: ["rb2b", "leadpipe", "hunter"],
    }});
  });
  await page.goto(`/dashboard/visitors/${process.env.E2E_VISITOR_ID ?? "seed-visitor"}`);
  await expect(page.locator("text=Resolved by").first()).toBeVisible({ timeout: 15_000 });
  await expect(page.locator("text=hunter").first()).toBeVisible({ timeout: 15_000 });
});
```
Note this needs the same seeded-visitor precondition as the skipped privacy-hold block
(`E2E_PRIVACY_HOLD_VISITOR`) — see the harness note below.

---

## 14. `/dashboard/settings` redirects client-side and paints a blank page first

**Severity: LOW.** Blast radius: one legacy bookmark route. Included because the repo already
contains the correct pattern two directories away.

**Location:** `apps/web/src/app/dashboard/settings/page.tsx:11-16` vs
`apps/web/src/app/dashboard/exports/page.tsx:1-7`

```tsx
// settings/page.tsx — client component, useEffect + router.replace, returns null
export default function SettingsRedirect() {
  const router = useRouter();
  useEffect(() => { router.replace("/dashboard/billing"); }, [router]);
  return null;
}
```
```tsx
// exports/page.tsx — server-side redirect(), correct
import { redirect } from "next/navigation";
export default function ExportsRedirect() { redirect("/dashboard/connectors"); }
```

The settings route renders `null` on the server and until hydration, so a slow client, a
hydration error, or JS-disabled gets a white screen with a 200 status instead of a redirect.

**Why it is currently untested:** `onboarding.spec.ts:361` ("Old /dashboard/settings
redirects to Billing") passes either way — Playwright waits for JS, so the client-side
redirect always resolves.

**Concrete failing scenario:** a crawler or an agent fetcher resolves `/dashboard/settings`
(it is protected, so this is mostly hypothetical) or a hydration error on the dashboard layout
strands the user on a permanently blank page with no navigation.

**The exact test that would catch it:**
```ts
test("/dashboard/settings redirects before any JS runs", async ({ browser }) => {
  const ctx  = await browser.newContext({ javaScriptEnabled: false,
                                          storageState: "e2e/.auth/user.json" });
  const page = await ctx.newPage();
  const res  = await page.goto("/dashboard/settings");
  expect(res?.url()).toContain("/dashboard/billing");
  await ctx.close();
});
```
(Same guard is worth adding for `/dashboard/exports`, which will pass today.)

---

## Cross-cutting notes

**A. The `.or(...).first()` assertion chain is the single biggest source of false green.**
Nine of the 13 specs end an assertion in a term that matches almost any render —
`page.locator("h1")` (`social.spec.ts:15,36`), `text=Dashboard` (`companies.spec.ts:41`),
`expect(page.locator("body")).not.toBeEmpty()` (used in `dashboard`, `visitors`, `agents`,
`companies`, `social`), or `expect(pageContent).toBeTruthy()` (`visitors.spec.ts:33,45`;
`agents.spec.ts:47`; `social.spec.ts:44`). These satisfy Playwright rules 1 and 2 while
asserting essentially nothing. Every "shows X or empty state" spec should be split into two
route-mocked tests — one asserting the data render, one asserting the empty render — so the
two cannot be confused.

**B. `connectors-ads-push-warning.spec.ts` is the model to copy.** It route-mocks every
backend call, fixtures the exact response shapes, and asserts a specific behavioural
contract (pre-push warning + post-push copy driven by backend fields, not a hardcoded
number). Every test proposed above follows its structure.

**C. The skipped privacy-hold block is real uncovered surface, not noise.**
`visitors.spec.ts:63-129` — five well-written tests gated behind
`test.skip(!process.env.E2E_PRIVACY_HOLD_VISITOR, ...)`. They cover the GDPR privacy-hold
Clear flow (AC-1/2/3/6/13) and never run. The blocker is the missing Clerk Playwright auth
harness, which is the **same** blocker cited for billing, exports, ads-audiences Phase 1
AC7, and cadence-bot-flag. Building that harness once (findings #1, #5, #6, #13 all need it)
unblocks five separate deferred gate sets. It is the highest-leverage single item in this
report.

**D. Documented convention vs reality: there is no zod and no react-hook-form in `apps/web`.**
`grep -rln 'react-hook-form|from "zod"' apps/web/src` returns **zero files**, despite
`process/context/all-context.md` listing "react-hook-form + zod for forms" as the TypeScript
convention and the brief asking for zod-boundary tests. Every form is raw `useState` — e.g.
`team/page.tsx:66` takes an invite address as `const [email, setEmail] = useState("")` and
submits `api.inviteTeamMember(email.trim().toLowerCase(), role)` with no shape validation at
all. There are no zod boundaries to test because there are none. Treat "add zod to the four
`<form>`-bearing pages" (`admin/request-logs`, `campaigns`, `social-accounts`, `team`) as a
prerequisite to any form-boundary test work, not as a test gap.

---

## Summary

1. The e2e web server runs with `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY=` blank, so
   `middleware.ts` takes its no-op branch and **route protection is never exercised** — the
   `.json` matcher trap is closed today but nothing holds it closed.
2. `outcomes/page.tsx` has no `isError` leg: a failed report renders **"Attributed revenue
   $0.00"**, and a failed goals fetch tells a user with 12 goals to create their first one.
3. `campaigns/page.tsx` has the same omission: a 500 renders **"No campaigns yet"**. Neither
   page is visited by any spec.
4. `visitors/page.tsx` fetches `site` and reads two of its booleans but ignores
   `tracking_enabled`, so an auto-paused site says "Once the pixel records a visit…".
   `auto_paused_at` is on the ORM but absent from `SiteOut` and the TS `Site` type entirely.
5. `api.ts:177` only redirects on 401 when `clerkToken` is *unset*, so an expired Clerk
   session errors inline on every page instead of reaching `/sign-in`.
6. `use-site-role.ts:24` collapses loading, fetch-failure, and site-missing onto `"owner"`,
   flashing every write CTA to viewers; its "shared cache" comment is false — `SiteSelector`
   uses a raw `useEffect`, so `["sites"]` is a second request.
7. Three genuine api-types↔Pydantic drifts: `DashboardOverview.outcomes` (causes a real N+1
   the endpoint exists to prevent), `VisitorStatsResponse.candidates`, and
   `VisitorDetailOut.resolution_provider` — all sent by the API, none reachable in TS.
8. Prices and limits across `lib/plans.ts`, the duplicated `PLANS` in `pricing/page.tsx`, the
   static `index.html`, and `billing.py` **agree today**; the feature lists already differ
   (Max is sold as "Unlimited websites" publicly and not in-app).
9. `contribution_enabled` / `benchmark_contribution_enabled` consent toggles exist in
   `SiteOut`/`SiteUpdate` with zero web surface — no way to grant or revoke.
10. The dominant test-quality problem is `.or(...).first()` chains ending in `h1` or
    `not.toBeEmpty()`; building the Clerk Playwright auth harness unblocks five separate
    deferred gate sets at once and is the highest-leverage next step.

**Status:** DONE_WITH_CONCERNS
**Summary:** 14 findings, ranked, from a read-only sweep of the Next.js dashboard and public
web surface. Six HIGH (Clerk-off e2e harness voiding all route-protection coverage; missing
`isError` branches on Outcomes and Campaigns that render fabricated `$0.00`/"no data";
tracking-disabled sites indistinguishable from no-traffic sites; expired-Clerk-session
non-redirect; `useSiteRole` failing open to "owner"). Three real api-types↔Pydantic drifts
verified field-by-field, one of which reintroduces the exact N+1 that
`GET /dashboard/overview` was built to collapse. Pricing numbers do **not** drift; plan
feature copy does. Every proposed test carries a selector read from component source and
obeys the four repo Playwright rules.
**Concerns/Blockers:** Two items marked UNVERIFIED inline — the nav-dim reason attribute in
`layout.tsx` (finding #9) and the site-settings dialog trigger's accessible name (finding
#12); both need one more read before their selectors are committed. Finding #13's test needs
a seeded real visitor, the same precondition as the already-skipped privacy-hold block. No
tests were run and no ports bound, per the constraint, so every finding is static-analysis
evidence rather than an observed failure. No `.env*` file was read.
