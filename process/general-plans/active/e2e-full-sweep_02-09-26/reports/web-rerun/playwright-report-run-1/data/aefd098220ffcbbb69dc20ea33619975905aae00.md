# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: connectors-ads.spec.ts >> Connectors — Ad Audiences >> Exclude List tab label + upload/clear behavior unchanged
- Location: e2e/connectors-ads.spec.ts:93:7

# Error details

```
Test timeout of 60000ms exceeded.
```

```
Error: locator.click: Test timeout of 60000ms exceeded.
Call log:
  - waiting for getByRole('tab', { name: 'Exclude List' })
    - locator resolved to <button role="tab" type="button" tabindex="-1" aria-selected="false" data-state="inactive" data-orientation="horizontal" data-radix-collection-item="" id="radix-:R2jtv97qj6:-trigger-import" aria-controls="radix-:R2jtv97qj6:-content-import" class="inline-flex items-center justify-center whitespace-nowrap rounded-full px-3 py-1.5 text-sm font-medium ring-offset-background transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:pointer-e…>Exclude List</button>
  - attempting click action
    2 × waiting for element to be visible, enabled and stable
      - element is visible, enabled and stable
      - scrolling into view if needed
      - done scrolling
      - <div class="absolute inset-0 bg-foreground/60 backdrop-blur-sm"></div> from <div role="dialog" aria-modal="true" aria-labelledby="tab-intro-title" class="fixed inset-0 z-[60] flex items-center justify-center p-4">…</div> subtree intercepts pointer events
    - retrying click action
    - waiting 20ms
    2 × waiting for element to be visible, enabled and stable
      - element is visible, enabled and stable
      - scrolling into view if needed
      - done scrolling
      - <div class="absolute inset-0 bg-foreground/60 backdrop-blur-sm"></div> from <div role="dialog" aria-modal="true" aria-labelledby="tab-intro-title" class="fixed inset-0 z-[60] flex items-center justify-center p-4">…</div> subtree intercepts pointer events
    - retrying click action
      - waiting 100ms
    - waiting for element to be visible, enabled and stable
    - element is visible, enabled and stable
    - scrolling into view if needed
    - done scrolling
    - <div class="absolute inset-0 bg-foreground/60 backdrop-blur-sm"></div> from <div role="dialog" aria-modal="true" aria-labelledby="tab-intro-title" class="fixed inset-0 z-[60] flex items-center justify-center p-4">…</div> subtree intercepts pointer events
  - retrying click action
    - waiting 500ms
    - waiting for element to be visible, enabled and stable
    - element is not stable
  89 × retrying click action
       - waiting 500ms
       - waiting for element to be visible, enabled and stable
       - element is visible, enabled and stable
       - scrolling into view if needed
       - done scrolling
       - <div class="absolute inset-0 bg-foreground/60 backdrop-blur-sm"></div> from <div role="dialog" aria-modal="true" aria-labelledby="tab-intro-title" class="fixed inset-0 z-[60] flex items-center justify-center p-4">…</div> subtree intercepts pointer events
  - retrying click action
    - waiting 500ms

```

# Page snapshot

```yaml
- generic [active] [ref=e1]:
  - generic [ref=e2]:
    - complementary [ref=e3]:
      - generic [ref=e4]:
        - heading "Beam" [level=1] [ref=e5]
        - paragraph [ref=e11]: demo@getbeam.fyi
      - navigation [ref=e12]:
        - paragraph [ref=e13]: Track
        - link "Overview" [ref=e14] [cursor=pointer]:
          - /url: /dashboard
        - link "Visitors" [ref=e20] [cursor=pointer]:
          - /url: /dashboard/visitors
        - link "Agents" [ref=e26] [cursor=pointer]:
          - /url: /dashboard/agents
        - link "Imported Contacts" [ref=e30] [cursor=pointer]:
          - /url: /dashboard/contacts
        - link "Segments" [ref=e34] [cursor=pointer]:
          - /url: /dashboard/segments
        - link "Campaigns" [ref=e39] [cursor=pointer]:
          - /url: /dashboard/campaigns
        - link "Outcomes" [ref=e43] [cursor=pointer]:
          - /url: /dashboard/outcomes
        - link "Connectors" [ref=e48] [cursor=pointer]:
          - /url: /dashboard/connectors
        - paragraph [ref=e51]: Engage
        - link "Feed" [ref=e52] [cursor=pointer]:
          - /url: /dashboard/feed
        - link "Drafts" [ref=e57] [cursor=pointer]:
          - /url: /dashboard/drafts
        - link "Social Accounts" [ref=e61] [cursor=pointer]:
          - /url: /dashboard/social-accounts
        - link "Feature Board" [ref=e65] [cursor=pointer]:
          - /url: /dashboard/feature-board
        - link "Referrals" [ref=e68] [cursor=pointer]:
          - /url: /dashboard/referrals
        - link "Team" [ref=e73] [cursor=pointer]:
          - /url: /dashboard/team
        - link "Billing" [ref=e77] [cursor=pointer]:
          - /url: /dashboard/billing
      - link "Free plan 0 / 10" [ref=e80] [cursor=pointer]:
        - /url: /dashboard/billing
        - generic [ref=e81]:
          - generic [ref=e82]: Free plan
          - generic [ref=e83]: 0 / 10
      - button "Help / Replay tour" [ref=e85] [cursor=pointer]
      - button "Sign out" [ref=e89] [cursor=pointer]
    - main [ref=e91]:
      - generic [ref=e92]:
        - generic [ref=e93]:
          - heading [level=1] [ref=e94]:
            - text: Connectors
            - button "About Connectors" [ref=e96] [cursor=pointer]
          - generic [ref=e100]:
            - combobox [ref=e101] [cursor=pointer]:
              - generic: Demo SaaS App
            - button "Site settings" [ref=e104] [cursor=pointer]
        - generic [ref=e108]:
          - tablist [ref=e109]:
            - tab "Ad Audiences" [selected] [ref=e110] [cursor=pointer]
            - tab "Connect CRM" [ref=e111] [cursor=pointer]
            - tab "Exclude List" [ref=e112] [cursor=pointer]
          - tabpanel "Ad Audiences" [ref=e113]:
            - generic [ref=e114]:
              - generic [ref=e120]:
                - heading "No ad account connected yet" [level=3] [ref=e121]
                - paragraph [ref=e122]: Connect an ad account below to push a segment straight into a custom audience, no CSV round-trips. Only hashed identifiers ever leave Beam.
              - generic [ref=e123]:
                - generic [ref=e124]:
                  - heading "Connect an ad account" [level=3] [ref=e125]
                  - paragraph [ref=e126]: Authorize Beam to sync segments into your ad platform as a custom audience. Emails are hashed before they leave Beam.
                - generic [ref=e127]:
                  - button "Connect Meta Custom Audiences" [ref=e128] [cursor=pointer]
                  - button "Connect Google Customer Match" [ref=e129] [cursor=pointer]
                  - button "LinkedIn Matched Audiences (coming soon)" [disabled]
            - generic [ref=e130]:
              - generic [ref=e131]:
                - heading "Export segment for ads" [level=3] [ref=e132]
                - paragraph [ref=e133]: Download a CSV file formatted for your ad platform.
              - generic [ref=e134]:
                - generic [ref=e135]:
                  - text: Segment
                  - combobox [ref=e136] [cursor=pointer]:
                    - generic: Select segment
                - generic [ref=e139]:
                  - text: Platform
                  - combobox [ref=e140] [cursor=pointer]:
                    - generic: Meta Custom Audiences
                - button "Download CSV" [disabled]
  - alert [ref=e143]
  - dialog [ref=e144]:
    - generic [ref=e146]:
      - heading "Connectors — move your data" [level=2] [ref=e147]
      - paragraph [ref=e148]: Export segments as CSV for ad platforms, push identified visitors into your CRM, and import known contacts — all in one place.
      - button "Got it" [ref=e150] [cursor=pointer]
```

# Test source

```ts
  1   | import { test, expect } from "@playwright/test";
  2   | 
  3   | // Ad Audiences tab — Phase 1 Foundation.
  4   | // AC1  : the tab renders and the CSV download still fires with unchanged params
  5   | // AC9  : the LinkedIn card is disabled, but LinkedIn CSV export still returns 200
  6   | // AC12 : the Exclude List tab label + upload/clear controls are unchanged
  7   | //
  8   | // Filename contains "connectors" so `npx playwright test connectors` picks it up.
  9   | 
  10  | test.describe("Connectors — Ad Audiences", () => {
  11  |   // The shared auth.setup storage state is occasionally dropped between specs
  12  |   // in this suite, which lands the page on the sign-in screen. Re-seed the JWT
  13  |   // per test before navigating so these assertions test the connectors page,
  14  |   // not the auth harness.
  15  |   test.beforeEach(async ({ page }) => {
  16  |     const res = await page.request.post(
  17  |       "http://localhost:8000/api/v1/auth/login",
  18  |       { data: { email: "demo@getbeam.fyi", password: "password123" } }
  19  |     );
  20  |     if (res.ok()) {
  21  |       const { access_token } = await res.json();
  22  |       await page.addInitScript((token) => {
  23  |         localStorage.setItem("auth_token", token as string);
  24  |         localStorage.setItem("beam_tour_done_v1", "1");
  25  |       }, access_token);
  26  |     }
  27  |     await page.goto("/dashboard/connectors");
  28  |     await page.waitForLoadState("networkidle");
  29  |   });
  30  | 
  31  |   // ── AC1 ────────────────────────────────────────────────
  32  |   test("Ad Audiences tab renders and CSV download fires unchanged query params", async ({
  33  |     page,
  34  |   }) => {
  35  |     await expect(
  36  |       page.getByRole("tab", { name: "Ad Audiences" })
  37  |     ).toBeVisible({ timeout: 15_000 });
  38  | 
  39  |     // The CSV export card still lives in this tab, below the connect panel.
  40  |     await expect(
  41  |       page.locator("h3:has-text('Export segment for ads')").first()
  42  |     ).toBeVisible({ timeout: 15_000 });
  43  |     await expect(
  44  |       page.getByRole("button", { name: "Download CSV" })
  45  |     ).toBeVisible({ timeout: 15_000 });
  46  | 
  47  |     // Query-param contract for the export endpoint is unchanged: the client
  48  |     // still calls /api/v1/exports/{site}/{segment}?platform={platform}.
  49  |     const token = await page.evaluate(() => localStorage.getItem("auth_token"));
  50  |     if (!token) return; // unauthenticated CI run — render assertions above still hold
  51  |     const res = await page.request.get(
  52  |       "http://localhost:8000/api/v1/exports/test_site/test_segment?platform=meta",
  53  |       { headers: { Authorization: `Bearer ${token}` } }
  54  |     );
  55  |     // 404 for an unknown site/segment is the expected shape; a 422 would mean
  56  |     // the query-param contract changed.
  57  |     expect([200, 404]).toContain(res.status());
  58  |   });
  59  | 
  60  |   test("Ad Audiences tab mounts the ad connect panel", async ({ page }) => {
  61  |     await expect(
  62  |       page.locator("h3:has-text('Connect an ad account')").first()
  63  |     ).toBeVisible({ timeout: 15_000 });
  64  |   });
  65  | 
  66  |   // ── AC9 ────────────────────────────────────────────────
  67  |   test("LinkedIn card is disabled; LinkedIn CSV export still returns 200", async ({
  68  |     page,
  69  |   }) => {
  70  |     const linkedinBtn = page.getByRole("button", {
  71  |       name: /LinkedIn Matched Audiences/,
  72  |     });
  73  |     await expect(linkedinBtn.first()).toBeVisible({ timeout: 15_000 });
  74  |     await expect(linkedinBtn.first()).toBeDisabled();
  75  |     await expect(linkedinBtn.first()).toContainText("coming soon");
  76  | 
  77  |     // Meta / Google stay enabled — the disable is specific to LinkedIn.
  78  |     await expect(
  79  |       page.getByRole("button", { name: /Connect Meta Custom Audiences/ }).first()
  80  |     ).toBeEnabled();
  81  | 
  82  |     // The CSV route for linkedin is untouched.
  83  |     const token = await page.evaluate(() => localStorage.getItem("auth_token"));
  84  |     if (!token) return;
  85  |     const res = await page.request.get(
  86  |       "http://localhost:8000/api/v1/exports/test_site/test_segment?platform=linkedin",
  87  |       { headers: { Authorization: `Bearer ${token}` } }
  88  |     );
  89  |     expect([200, 404]).toContain(res.status());
  90  |   });
  91  | 
  92  |   // ── AC12 ───────────────────────────────────────────────
  93  |   test("Exclude List tab label + upload/clear behavior unchanged", async ({
  94  |     page,
  95  |   }) => {
  96  |     const tab = page.getByRole("tab", { name: "Exclude List" });
  97  |     await expect(tab).toBeVisible({ timeout: 15_000 });
> 98  |     await tab.click();
      |               ^ Error: locator.click: Test timeout of 60000ms exceeded.
  99  | 
  100 |     await expect(
  101 |       page.locator("h3:has-text('Known contacts')").first()
  102 |     ).toBeVisible({ timeout: 15_000 });
  103 |     await expect(
  104 |       page.getByRole("button", { name: "Upload CSV" })
  105 |     ).toBeVisible({ timeout: 15_000 });
  106 |   });
  107 | 
  108 |   test("Connect CRM tab is untouched by the Ad Audiences work", async ({
  109 |     page,
  110 |   }) => {
  111 |     const tab = page.getByRole("tab", { name: "Connect CRM" });
  112 |     await expect(tab).toBeVisible({ timeout: 15_000 });
  113 |     await tab.click();
  114 |     await expect(
  115 |       page.locator("h3:has-text('Connect a CRM')").first()
  116 |     ).toBeVisible({ timeout: 15_000 });
  117 |   });
  118 | });
  119 | 
```