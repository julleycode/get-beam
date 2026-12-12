# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: onboarding.spec.ts >> Onboarding — Platform Detection >> AC-9: cross-tenant disclosure is visible on the pixel-install step
- Location: e2e/onboarding.spec.ts:253:7

# Error details

```
Error: expect(locator).toBeVisible() failed

Locator: locator('text=Install tracking pixel')
Expected: visible
Timeout: 10000ms
Error: element(s) not found

Call log:
  - Expect "toBeVisible" with timeout 10000ms
  - waiting for locator('text=Install tracking pixel')

```

```yaml
- banner:
  - heading "Beam" [level=1]
  - link "Exit to dashboard":
    - /url: /dashboard
- main:
  - text: 1 Add Site 2 Install Pixel
  - heading "Add your website" [level=3]
  - paragraph: Enter your website URL and we'll auto-detect the best way to install tracking
  - paragraph:
    - text: Your Free plan includes 1 website. Upgrade to add more.
    - link "View plans":
      - /url: /pricing
  - text: Site name
  - textbox "Site name":
    - /placeholder: My Store
    - text: Test Disclosure
  - text: Site URL
  - textbox "Site URL":
    - /placeholder: https://mystore.com
    - text: https://example.com
  - text: Description (helps AI generate better campaigns)
  - textbox "Description (helps AI generate better campaigns)":
    - /placeholder: We sell handmade candles for wellness enthusiasts...
  - button "Continue"
- alert
```

# Test source

```ts
  161 | 
  162 |     // Should show WordPress platform badge
  163 |     const badge = page.locator("span.rounded-full:has-text('WordPress')");
  164 |     await expect(badge).toBeVisible({ timeout: 5000 });
  165 | 
  166 |     // Should show GTM badge (mock sets has_gtm + gtm_id)
  167 |     await expect(page.locator("text=GTM: GTM-TEST123")).toBeVisible();
  168 | 
  169 |     // Should show Download Plugin button
  170 |     await expect(
  171 |       page.locator('button:has-text("Download WordPress Plugin")')
  172 |     ).toBeVisible();
  173 | 
  174 |     // Should have Verify button
  175 |     await expect(
  176 |       page.locator('button:has-text("Verify Installation")')
  177 |     ).toBeVisible();
  178 |   });
  179 | 
  180 |   test("Wix detection — shows guided steps", async ({ page }) => {
  181 |     await mockDetectPlatform(page, {
  182 |       platform: "wix",
  183 |       confidence: 0.9,
  184 |       has_gtm: false,
  185 |       gtm_id: null,
  186 |     });
  187 | 
  188 |     await fillCreateForm(page, "Test Wix", "https://example-wixsite.com");
  189 |     await waitForDetection(page);
  190 | 
  191 |     // Should show Wix platform badge
  192 |     const badge = page.locator("span.rounded-full:has-text('Wix')");
  193 |     await expect(badge).toBeVisible({ timeout: 5000 });
  194 | 
  195 |     // Should show numbered steps (use specific step titles)
  196 |     await expect(page.locator("h4:has-text('Open Wix Settings')")).toBeVisible();
  197 |     await expect(page.locator("h4:has-text('Custom Code')")).toBeVisible();
  198 | 
  199 |     // Should show code snippet
  200 |     await expect(page.locator("text=Code Snippet")).toBeVisible();
  201 |     await expect(
  202 |       page.getByRole("button", { name: "Copy", exact: true })
  203 |     ).toBeVisible();
  204 | 
  205 |     // Should have Verify button
  206 |     await expect(
  207 |       page.locator('button:has-text("Verify Installation")')
  208 |     ).toBeVisible();
  209 |   });
  210 | 
  211 |   test("Unknown platform — shows manual install guide", async ({ page }) => {
  212 |     test.slow();
  213 | 
  214 |     await fillCreateForm(page, "Test Unknown", "https://example.com");
  215 |     await waitForDetection(page);
  216 | 
  217 |     // Should show "Custom Website" badge
  218 |     const badge = page.locator("text=Custom Website");
  219 |     await expect(badge).toBeVisible({ timeout: 5000 });
  220 | 
  221 |     // Should show code snippet for manual install
  222 |     await expect(page.locator("text=Code Snippet")).toBeVisible();
  223 |     await expect(
  224 |       page.getByRole("button", { name: "Copy", exact: true })
  225 |     ).toBeVisible();
  226 | 
  227 |     // Should have Verify button
  228 |     await expect(
  229 |       page.locator('button:has-text("Verify Installation")')
  230 |     ).toBeVisible();
  231 |   });
  232 | 
  233 |   test("Platform detection shows spinner while detecting", async ({
  234 |     page,
  235 |   }) => {
  236 |     await fillCreateForm(page, "Test Spinner", "https://example.com");
  237 | 
  238 |     // Should show spinner/detecting state
  239 |     // Detecting text + spinner render together under the same `detecting` state.
  240 |     // Catch that transient state ONCE (whichever is present) — two sequential
  241 |     // toBeVisible checks raced the detection window and flaked when it was fast.
  242 |     await expect(
  243 |       page
  244 |         .locator("text=Detecting your platform")
  245 |         .or(page.locator(".animate-spin"))
  246 |         .first()
  247 |     ).toBeVisible({ timeout: 10_000 });
  248 | 
  249 |     // Wait for it to finish
  250 |     await expect(page.locator(".animate-spin")).toBeHidden({ timeout: 30_000 });
  251 |   });
  252 | 
  253 |   test("AC-9: cross-tenant disclosure is visible on the pixel-install step", async ({
  254 |     page,
  255 |   }) => {
  256 |     test.slow();
  257 | 
  258 |     await fillCreateForm(page, "Test Disclosure", "https://example.com");
  259 |     // Present from the moment the install step renders — deliberately outside
  260 |     // the detection branch, so it shows before AND during pixel install.
> 261 |     await expect(page.locator("text=Install tracking pixel")).toBeVisible({
      |                                                               ^ Error: expect(locator).toBeVisible() failed
  262 |       timeout: 10_000,
  263 |     });
  264 | 
  265 |     const disclosure = page.locator('[data-testid="cross-tenant-disclosure"]');
  266 |     await expect(disclosure).toBeVisible({ timeout: 15_000 });
  267 |     await expect(disclosure).toContainText("cross-tenant identity");
  268 |   });
  269 | 
  270 |   test("Snippet contains site ID and tracker.js URL", async ({ page }) => {
  271 |     test.slow();
  272 | 
  273 |     await fillCreateForm(page, "Test Snippet", "https://example.com");
  274 |     await waitForDetection(page);
  275 | 
  276 |     // Get the snippet text
  277 |     const snippetEl = page.locator("pre");
  278 |     const snippetText = await snippetEl.textContent();
  279 | 
  280 |     expect(snippetText).toContain("tracker.js");
  281 |     expect(snippetText).toContain("data-site=");
  282 |     expect(snippetText).toContain("data-api=");
  283 |   });
  284 | 
  285 |   test("Copy button copies snippet to clipboard", async ({ page, context }) => {
  286 |     test.slow();
  287 | 
  288 |     // Grant clipboard permissions
  289 |     await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  290 | 
  291 |     await fillCreateForm(page, "Test Copy", "https://example.com");
  292 |     await waitForDetection(page);
  293 | 
  294 |     // Click copy button
  295 |     const copyBtn = page.getByRole("button", { name: "Copy", exact: true });
  296 |     await copyBtn.click();
  297 | 
  298 |     // Button should change to "Copied!"
  299 |     await expect(page.locator('button:has-text("Copied!")')).toBeVisible();
  300 | 
  301 |     // Should revert back after 2s
  302 |     await expect(copyBtn).toHaveText("Copy", { timeout: 5000 });
  303 |   });
  304 | });
  305 | 
  306 | test.describe("Onboarding — Verify Flow", () => {
  307 |   test("Verify button shows checking state", async ({ page }) => {
  308 |     test.slow();
  309 | 
  310 |     await page.goto("/dashboard/onboarding");
  311 |     await fillCreateForm(page, "Test Verify", "https://example.com");
  312 |     await waitForDetection(page);
  313 | 
  314 |     // Click verify
  315 |     const verifyBtn = page.locator('button:has-text("Verify Installation")');
  316 |     await verifyBtn.click();
  317 | 
  318 |     // Should show checking state
  319 |     await expect(
  320 |       page.locator('button:has-text("Checking your website")')
  321 |     ).toBeVisible();
  322 | 
  323 |     // Wait for result (will be "not found" since pixel isn't really installed)
  324 |     await expect(
  325 |       page.locator('button:has-text("Verify Installation")')
  326 |     ).toBeVisible({ timeout: 30_000 });
  327 |   });
  328 | });
  329 | 
  330 | test.describe("Per-site management — Site settings dialog + Settings redirect", () => {
  331 |   // The Settings tab was dissolved. Per-site pixel/consent management moved into
  332 |   // the "Site settings" dialog (gear next to the site picker); the old
  333 |   // /dashboard/settings route now redirects to Billing.
  334 |   let testSiteId: string;
  335 | 
  336 |   test.beforeAll(async ({ browser }) => {
  337 |     // Create a test site via API so the site picker + dialog have data to show.
  338 |     const context = await browser.newContext({
  339 |       storageState: "e2e/.auth/user.json",
  340 |     });
  341 |     const page = await context.newPage();
  342 |     await page.goto("/");
  343 |     const token = await page.evaluate(() => localStorage.getItem("auth_token"));
  344 | 
  345 |     if (token) {
  346 |       const res = await page.request.post(`${API_BASE}/api/v1/sites/`, {
  347 |         headers: {
  348 |           Authorization: `Bearer ${token}`,
  349 |           "Content-Type": "application/json",
  350 |         },
  351 |         data: { name: "E2E Test Site", url: "https://e2e-test.example.com" },
  352 |       });
  353 |       if (res.ok()) {
  354 |         const data = await res.json();
  355 |         testSiteId = data.site_id;
  356 |       }
  357 |     }
  358 |     await context.close();
  359 |   });
  360 | 
  361 |   test("Old /dashboard/settings redirects to Billing", async ({ page }) => {
```