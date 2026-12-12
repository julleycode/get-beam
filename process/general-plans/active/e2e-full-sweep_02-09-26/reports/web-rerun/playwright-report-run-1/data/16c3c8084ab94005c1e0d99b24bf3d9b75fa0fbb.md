# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: onboarding.spec.ts >> Onboarding — Platform Detection >> WordPress detection — shows Download Plugin + GTM badge
- Location: e2e/onboarding.spec.ts:149:7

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
    - text: Test WordPress
  - text: Site URL
  - textbox "Site URL":
    - /placeholder: https://mystore.com
    - text: https://example-blog.com
  - text: Description (helps AI generate better campaigns)
  - textbox "Description (helps AI generate better campaigns)":
    - /placeholder: We sell handmade candles for wellness enthusiasts...
  - button "Continue"
- alert
```

# Test source

```ts
  1   | import { test, expect, type Page } from "@playwright/test";
  2   | 
  3   | const API_BASE = "http://localhost:8000";
  4   | 
  5   | // ─── Helpers ───────────────────────────────────────────────
  6   | 
  7   | /** Delete a site via API (cleanup) */
  8   | async function deleteSiteIfExists(page: Page, siteId: string) {
  9   |   // Best-effort cleanup — ignore errors
  10  |   try {
  11  |     const token = await page.evaluate(() => localStorage.getItem("auth_token"));
  12  |     if (token) {
  13  |       await page.request.delete(`${API_BASE}/api/v1/sites/${siteId}`, {
  14  |         headers: { Authorization: `Bearer ${token}` },
  15  |       });
  16  |     }
  17  |   } catch {
  18  |     // ignore
  19  |   }
  20  | }
  21  | 
  22  | /** Fill in the "Add Site" form and submit */
  23  | async function fillCreateForm(
  24  |   page: Page,
  25  |   name: string,
  26  |   url: string,
  27  |   description = ""
  28  | ) {
  29  |   await page.fill('input#name', name);
  30  |   await page.fill('input#url', url);
  31  |   if (description) {
  32  |     await page.fill('textarea#desc', description);
  33  |   }
  34  |   await page.click('button[type="submit"]');
  35  | }
  36  | 
  37  | /**
  38  |  * Mock the backend platform-detection endpoint with a canned response.
  39  |  *
  40  |  * detect-platform fetches the target site server-side; live third-party
  41  |  * sites made these tests flaky in CI (large pages exceed the detector's
  42  |  * 15s fetch timeout → "unknown" → no badge). Fulfilling at the network
  43  |  * layer keeps the full UI flow (create site → install step → guide
  44  |  * rendering) real while making detection deterministic.
  45  |  *
  46  |  * The dashboard calls the API cross-origin (localhost:3000 → :8000) with
  47  |  * an Authorization header, so the browser sends a CORS preflight — the
  48  |  * handler must answer the OPTIONS request and include CORS headers on
  49  |  * the fulfilled response, or the mock silently fails and the UI falls
  50  |  * back to "unknown".
  51  |  */
  52  | async function mockDetectPlatform(
  53  |   page: Page,
  54  |   response: {
  55  |     platform: string;
  56  |     confidence: number;
  57  |     has_gtm: boolean;
  58  |     gtm_id: string | null;
  59  |   }
  60  | ) {
  61  |   await page.route("**/api/v1/sites/detect-platform", async (route) => {
  62  |     if (route.request().method() === "OPTIONS") {
  63  |       await route.fulfill({
  64  |         status: 204,
  65  |         headers: {
  66  |           "access-control-allow-origin": "*",
  67  |           "access-control-allow-methods": "POST, OPTIONS",
  68  |           "access-control-allow-headers": "authorization, content-type",
  69  |         },
  70  |       });
  71  |       return;
  72  |     }
  73  |     await route.fulfill({
  74  |       json: response,
  75  |       headers: { "access-control-allow-origin": "*" },
  76  |     });
  77  |   });
  78  | }
  79  | 
  80  | /** Wait for platform detection to finish (spinner disappears) */
  81  | async function waitForDetection(page: Page) {
  82  |   // First wait for the "install" step to appear
> 83  |   await expect(page.locator("text=Install tracking pixel")).toBeVisible({
      |                                                             ^ Error: expect(locator).toBeVisible() failed
  84  |     timeout: 10_000,
  85  |   });
  86  | 
  87  |   // Wait for the spinner to disappear (detection complete)
  88  |   // The spinner has class animate-spin
  89  |   await expect(page.locator(".animate-spin")).toBeHidden({ timeout: 30_000 });
  90  | }
  91  | 
  92  | // ─── Test Suite ────────────────────────────────────────────
  93  | 
  94  | test.describe("Onboarding — Platform Detection", () => {
  95  |   test.beforeEach(async ({ page }) => {
  96  |     await page.goto("/dashboard/onboarding");
  97  |     // Ensure we're on the create step
  98  |     await expect(page.locator("text=Add your website")).toBeVisible();
  99  |   });
  100 | 
  101 |   test("Step 1: Create form is visible with all fields", async ({ page }) => {
  102 |     await expect(page.locator('input#name')).toBeVisible();
  103 |     await expect(page.locator('input#url')).toBeVisible();
  104 |     await expect(page.locator('textarea#desc')).toBeVisible();
  105 |     await expect(page.locator('button[type="submit"]')).toBeVisible();
  106 |     await expect(page.locator('button[type="submit"]')).toHaveText("Continue");
  107 |   });
  108 | 
  109 |   test("Step 1: Progress bar shows 2 steps", async ({ page }) => {
  110 |     await expect(page.locator("text=Add Site")).toBeVisible();
  111 |     await expect(page.locator("text=Install Pixel")).toBeVisible();
  112 |   });
  113 | 
  114 |   test("Shopify detection — shows Connect Shopify Store", async ({ page }) => {
  115 |     // Detection mocked — a live large Shopify storefront (gymshark.com) was
  116 |     // the same CI flake class as the old Wix test: the page exceeded the
  117 |     // detector's 15s fetch timeout → "unknown" → no badge. The full UI flow
  118 |     // (create → install step → Connect Shopify card) stays real.
  119 |     await mockDetectPlatform(page, {
  120 |       platform: "shopify",
  121 |       confidence: 0.9,
  122 |       has_gtm: false,
  123 |       gtm_id: null,
  124 |     });
  125 | 
  126 |     await fillCreateForm(page, "Test Shopify", "https://example-store.com");
  127 |     await waitForDetection(page);
  128 | 
  129 |     // Should show Shopify platform badge
  130 |     const badge = page.locator("span.rounded-full:has-text('Shopify')");
  131 |     await expect(badge).toBeVisible({ timeout: 5000 });
  132 | 
  133 |     // Should show "Connect Shopify Store" card
  134 |     await expect(
  135 |       page.locator("text=Connect Shopify Store")
  136 |     ).toBeVisible();
  137 | 
  138 |     // Should have the shop domain input
  139 |     await expect(
  140 |       page.locator('input[placeholder="mystore.myshopify.com"]')
  141 |     ).toBeVisible();
  142 | 
  143 |     // Should have Verify button
  144 |     await expect(
  145 |       page.locator('button:has-text("Verify Installation")')
  146 |     ).toBeVisible();
  147 |   });
  148 | 
  149 |   test("WordPress detection — shows Download Plugin + GTM badge", async ({
  150 |     page,
  151 |   }) => {
  152 |     await mockDetectPlatform(page, {
  153 |       platform: "wordpress",
  154 |       confidence: 0.95,
  155 |       has_gtm: true,
  156 |       gtm_id: "GTM-TEST123",
  157 |     });
  158 | 
  159 |     await fillCreateForm(page, "Test WordPress", "https://example-blog.com");
  160 |     await waitForDetection(page);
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
```