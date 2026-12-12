# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: onboarding-canary.spec.ts >> Onboarding canary >> a visit that never lands still reveals the map, and never claims a catch
- Location: e2e/onboarding-canary.spec.ts:220:7

# Error details

```
Error: expect(locator).toBeVisible() failed

Locator: getByTestId('canary-map')
Expected: visible
Timeout: 5000ms
Error: element(s) not found

Call log:
  - Expect "toBeVisible" with timeout 5000ms
  - waiting for getByTestId('canary-map')

```

```yaml
- banner:
  - heading "Beam" [level=1]
  - link "Exit to dashboard":
    - /url: /dashboard
- main:
  - text: beam
  - button "exit"
  - main:
    - paragraph: didn't catch your visit — adblocker, DNT/GPC (we honor both), or the tab never loaded.
    - paragraph: "but here's what your connection alone says:"
    - text: Hanoi · VN Viettel Group · your ISP
    - paragraph: couldn't load the map here — something is blocking the tiles.
    - button "ok, what now?"
- alert
```

# Test source

```ts
  133 | 
  134 | /** The chat's site form. NOT `input#name` — that is the classic (no-?welcome) form. */
  135 | const SITE_URL_INPUT = "input#ob-site-url";
  136 | 
  137 | /**
  138 |  * Open the chat.
  139 |  *
  140 |  * The reload is not superstition: on the FIRST navigation after Next's dev
  141 |  * server compiles this route it can serve a partially-written chunk, which the
  142 |  * browser reports as `SyntaxError: Invalid or unexpected token` and leaves the
  143 |  * transcript empty. A second navigation always gets the finished chunk. This is
  144 |  * a dev-server artifact — `npm run build` compiles the same source cleanly —
  145 |  * but `playwright.config.ts` runs the suite against `npm run dev`, so the suite
  146 |  * has to tolerate it or it flakes on whichever spec compiles the route first.
  147 |  */
  148 | async function openChat(page: Page) {
  149 |   await page.goto("/dashboard/onboarding?welcome=1");
  150 |   const chat = page.locator(".ob-chat");
  151 |   try {
  152 |     await expect(chat).not.toBeEmpty({ timeout: 8_000 });
  153 |   } catch {
  154 |     await page.reload();
  155 |     await expect(chat).not.toBeEmpty({ timeout: 20_000 });
  156 |   }
  157 | }
  158 | 
  159 | /** Walk the scripted welcome lines and press through to the canary step. */
  160 | async function reachCanaryGo(page: Page) {
  161 |   await openChat(page);
  162 |   const go = page.getByRole("button", { name: /let's do it/i });
  163 |   await expect(go).toBeVisible({ timeout: 20_000 });
  164 |   await go.click();
  165 |   await expect(page.getByRole("button", { name: /catch me/i })).toBeVisible({
  166 |     timeout: 20_000,
  167 |   });
  168 | }
  169 | 
  170 | test.describe("Onboarding canary", () => {
  171 |   test.beforeEach(async ({ page }) => {
  172 |     await prepare(page);
  173 |     await mockTiles(page);
  174 |     await mockFeedback(page);
  175 |   });
  176 | 
  177 |   test("canary_go opens getbeam.fyi with ?beam=canary in a new tab", async ({
  178 |     page,
  179 |   }) => {
  180 |     await mockCanary(page, [NOT_LANDED_NO_GEO]);
  181 |     await reachCanaryGo(page);
  182 | 
  183 |     await page.getByRole("button", { name: /catch me/i }).click();
  184 | 
  185 |     const opened = await page.evaluate(
  186 |       () => (window as unknown as { __opened: string[] }).__opened,
  187 |     );
  188 |     // ?beam=canary, NOT the legacy funnel's ?beam=demo — onboarding traffic
  189 |     // has to stay separable in the events table.
  190 |     expect(opened).toEqual(["https://getbeam.fyi/?beam=canary"]);
  191 | 
  192 |     await expect(page.getByTestId("canary-listen")).toBeVisible();
  193 |   });
  194 | 
  195 |   test("landing on the second poll reveals the map, city and network", async ({
  196 |     page,
  197 |   }) => {
  198 |     // First poll misses (the user has not loaded the page yet), second lands.
  199 |     await mockCanary(page, [NOT_LANDED_WITH_GEO, LANDED]);
  200 |     await reachCanaryGo(page);
  201 |     await page.getByRole("button", { name: /catch me/i }).click();
  202 | 
  203 |     const reveal = page.getByTestId("canary-reveal");
  204 |     await expect(reveal).toBeVisible({ timeout: 30_000 });
  205 | 
  206 |     await expect(page.getByTestId("canary-place")).toContainText("Hanoi");
  207 |     await expect(page.getByTestId("canary-place")).toContainText("VN");
  208 |     await expect(page.getByTestId("canary-network")).toContainText("Viettel Group");
  209 |     await expect(page.getByTestId("canary-pages")).toContainText("/pricing");
  210 |     await expect(page.getByTestId("canary-map")).toBeVisible();
  211 | 
  212 |     // The honesty caption this used to assert was removed from the product at
  213 |     // 3e2ddb5; the accuracy circle carries that message now. Never restore an
  214 |     // IP-bearing caption to make an assertion pass — D6 forbids the token.
  215 |     // OSM attribution is mandatory under the tile usage policy and must not be
  216 |     // hidden. Asserting it here so a future CSS tidy-up cannot quietly drop it.
  217 |     await expect(reveal.getByRole("link", { name: /OpenStreetMap/i })).toBeVisible();
  218 |   });
  219 | 
  220 |   test("a visit that never lands still reveals the map, and never claims a catch", async ({
  221 |     page,
  222 |   }) => {
  223 |     // The VPN / adblocker / DNT cohort. Geo comes from the caller's own IP and
  224 |     // is NOT gated on the visit, so this whole cohort must still get a reveal.
  225 |     test.setTimeout(180_000);
  226 |     await mockCanary(page, [NOT_LANDED_WITH_GEO]);
  227 |     await reachCanaryGo(page);
  228 |     await page.getByRole("button", { name: /catch me/i }).click();
  229 | 
  230 |     await expect(page.getByTestId("canary-reveal")).toBeVisible({
  231 |       timeout: 150_000,
  232 |     });
> 233 |     await expect(page.getByTestId("canary-map")).toBeVisible();
      |                                                  ^ Error: expect(locator).toBeVisible() failed
  234 |     // NEVER fake a detection — the legacy funnel's setTimeout(advance, 3600)
  235 |     // claimed a catch it never made.
  236 |     await expect(page.locator(".ob-chat")).toContainText("didn't catch your visit");
  237 |     await expect(page.locator(".ob-chat")).not.toContainText("got you.");
  238 |   });
  239 | 
  240 |   test("timing out with no geo says so honestly and renders no map", async ({
  241 |     page,
  242 |   }) => {
  243 |     test.setTimeout(180_000);
  244 |     await mockCanary(page, [NOT_LANDED_NO_GEO]);
  245 |     await reachCanaryGo(page);
  246 |     await page.getByRole("button", { name: /catch me/i }).click();
  247 | 
  248 |     // Nothing at all to show → one honest line, straight on to site setup.
  249 |     await expect(page.locator(".ob-chat")).toContainText("couldn't catch you", {
  250 |       timeout: 150_000,
  251 |     });
  252 |     await expect(page.getByTestId("canary-map")).toHaveCount(0);
  253 |     await expect(page.getByTestId("canary-reveal")).toHaveCount(0);
  254 |     await expect(page.locator(SITE_URL_INPUT)).toBeVisible({ timeout: 20_000 });
  255 |   });
  256 | 
  257 |   test('"not quite" POSTs the checked reasons', async ({ page }) => {
  258 |     await mockCanary(page, [LANDED]);
  259 |     await reachCanaryGo(page);
  260 |     await page.getByRole("button", { name: /catch me/i }).click();
  261 | 
  262 |     await expect(page.getByTestId("canary-reveal")).toBeVisible({ timeout: 30_000 });
  263 |     await page.getByRole("button", { name: /ok, what now/i }).click();
  264 | 
  265 |     await page.getByRole("button", { name: /not quite/i }).click();
  266 |     await expect(page.getByTestId("identity-feedback-form")).toBeVisible();
  267 | 
  268 |     await page.locator('input[value="wrong_city"]').check();
  269 |     await page.locator('input[value="vpn_or_proxy"]').check();
  270 | 
  271 |     const request = page.waitForRequest(
  272 |       (r) =>
  273 |         r.url().includes("/api/v1/onboarding/identity-feedback") &&
  274 |         r.method() === "POST",
  275 |     );
  276 |     await page.getByRole("button", { name: /send it/i }).click();
  277 |     const posted = await request;
  278 | 
  279 |     const body = JSON.parse(posted.postData() || "{}");
  280 |     expect(body.reasons).toEqual(["wrong_city", "vpn_or_proxy"]);
  281 |     // We record exactly what was on screen, so the feedback is analysable.
  282 |     expect(body.shown.city).toBe("Hanoi");
  283 |     expect(body.shown.org).toBe("Viettel Group");
  284 | 
  285 |     // Optimistic: the flow advances without waiting on the write.
  286 |     await expect(page.locator(SITE_URL_INPUT)).toBeVisible({ timeout: 20_000 });
  287 |   });
  288 | 
  289 |   test("skipping the canary lands straight on the site step", async ({ page }) => {
  290 |     await mockCanary(page, [LANDED]);
  291 |     await reachCanaryGo(page);
  292 | 
  293 |     await page.getByRole("button", { name: /skip, i'll just install/i }).click();
  294 | 
  295 |     await expect(page.locator(SITE_URL_INPUT)).toBeVisible({ timeout: 20_000 });
  296 |     await expect(page.getByTestId("canary-listen")).toHaveCount(0);
  297 |   });
  298 | 
  299 |   test("reduced motion reveals every line immediately", async ({ page }) => {
  300 |     await page.emulateMedia({ reducedMotion: "reduce" });
  301 |     await mockCanary(page, [LANDED]);
  302 | 
  303 |     await page.goto("/dashboard/onboarding?welcome=1");
  304 |     // No typing cadence: all three welcome lines plus the control are present
  305 |     // as soon as the step mounts.
  306 |     await expect(page.getByRole("button", { name: /let's do it/i })).toBeVisible({
  307 |       timeout: 5_000,
  308 |     });
  309 |     await expect(page.locator(".ob-chat")).toContainText("the stupidly easy way");
  310 | 
  311 |     await page.getByRole("button", { name: /let's do it/i }).click();
  312 |     await expect(page.getByRole("button", { name: /catch me/i })).toBeVisible({
  313 |       timeout: 5_000,
  314 |     });
  315 |     await expect(page.locator(".ob-chat")).toContainText("i'm going to catch you");
  316 |   });
  317 | });
  318 | 
```