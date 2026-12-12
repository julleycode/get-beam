# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: linkedin-connect-wizard.spec.ts >> LinkedIn connect wizard >> AC3: signed-in probe response auto-advances to the connect step with no click
- Location: e2e/linkedin-connect-wizard.spec.ts:148:7

# Error details

```
Error: expect(locator).toBeVisible() failed

Locator: getByTestId('wizard-step-signin')
Expected: visible
Timeout: 5000ms
Error: element(s) not found

Call log:
  - Expect "toBeVisible" with timeout 5000ms
  - waiting for getByTestId('wizard-step-signin')

```

```yaml
- dialog "Connect LinkedIn":
  - heading "Connect LinkedIn" [level=2]
  - img
  - text: Browser 2 Install 3 Sign in 4 Connect
  - paragraph: Add the Beam browser add-on. It connects LinkedIn in one click, so you never have to copy anything by hand.
  - paragraph: What the add-on can see
  - paragraph: Only your LinkedIn sign-in for linkedin.com, so Beam can send connection requests on your behalf.
  - paragraph: What it does not do
  - paragraph: It doesn't look at any other site you visit, it never posts anything on its own, and Beam doesn't keep a copy of your raw LinkedIn sign-in.
  - button "Get the add-on"
  - button "I've installed it"
  - paragraph: "\"Get the add-on\" opens the Chrome Web Store in a new tab. Once it's added, come back here and click \"I've installed it\" to refresh this page so Beam can see it."
  - button "Rather not install anything? Use the manual option"
  - button "Close"
```

# Test source

```ts
  54  |       document.documentElement.dataset.beamExtension = "1";
  55  |     }
  56  |   }, opts);
  57  | }
  58  | 
  59  | /** Flip the synthetic extension-installed signal at runtime (AC2's proxy). */
  60  | async function signalInstalled(page: Page) {
  61  |   await page.evaluate(() => {
  62  |     (window as unknown as { __beamStub: { installed: boolean } }).__beamStub.installed = true;
  63  |     document.documentElement.dataset.beamExtension = "1";
  64  |     window.dispatchEvent(new CustomEvent("beam-extension-detected"));
  65  |   });
  66  | }
  67  | 
  68  | /** Flip the synthetic LinkedIn-signed-in signal at runtime. */
  69  | async function signalSignedIn(page: Page) {
  70  |   await page.evaluate(() => {
  71  |     (window as unknown as { __beamStub: { signedIn: boolean } }).__beamStub.signedIn = true;
  72  |   });
  73  | }
  74  | 
  75  | async function mockOutreachApi(page: Page, connected = false) {
  76  |   await page.route("**/social/accounts/linkedin/outreach-status", (route) =>
  77  |     route.fulfill({
  78  |       status: 200,
  79  |       contentType: "application/json",
  80  |       body: JSON.stringify({ configured: true, outreach_connected: connected }),
  81  |     })
  82  |   );
  83  |   await page.route("**/social/accounts/linkedin/outreach-connect", (route) =>
  84  |     route.fulfill({
  85  |       status: 200,
  86  |       contentType: "application/json",
  87  |       body: JSON.stringify({ ok: true, name: "Mock LinkedIn User" }),
  88  |     })
  89  |   );
  90  | }
  91  | 
  92  | async function openWizard(page: Page) {
  93  |   await page.goto("/dashboard/social-accounts");
  94  |   const launch = page.getByRole("button", {
  95  |     name: /^(Connect|Reconnect) LinkedIn$/,
  96  |   });
  97  |   await expect(launch.first()).toBeVisible({ timeout: 20_000 });
  98  |   await launch.first().click();
  99  |   await expect(page.getByTestId("wizard-progress")).toBeVisible();
  100 | }
  101 | 
  102 | test.describe("LinkedIn connect wizard", () => {
  103 |   test("AC1 + AC13: Step 1 auto-passes on Chrome; install step shows permission copy before the CTA", async ({
  104 |     page,
  105 |   }) => {
  106 |     await mockOutreachApi(page);
  107 |     await stubExtension(page, { installed: false, signedIn: false });
  108 |     await openWizard(page);
  109 | 
  110 |     // No click needed to leave the browser-check step.
  111 |     await expect(page.getByTestId("wizard-step-install")).toBeVisible();
  112 |     await expect(page.getByTestId("wizard-step-browser")).toHaveCount(0);
  113 | 
  114 |     // AC13: transparency block appears BEFORE the install CTA in DOM order.
  115 |     const step = page.getByTestId("wizard-step-install");
  116 |     await expect(page.getByTestId("wizard-permission-transparency")).toBeVisible();
  117 |     const order = await step.evaluate((el) => {
  118 |       const kids = Array.from(el.querySelectorAll("*"));
  119 |       const copy = kids.findIndex(
  120 |         (k) => (k as HTMLElement).dataset?.testid === "wizard-permission-transparency"
  121 |       );
  122 |       const cta = kids.findIndex((k) => k.textContent?.trim() === "Get the add-on");
  123 |       return { copy, cta };
  124 |     });
  125 |     expect(order.copy).toBeGreaterThanOrEqual(0);
  126 |     expect(order.cta).toBeGreaterThan(order.copy);
  127 | 
  128 |     // Copy must never promise silent install detection (FEASIBILITY NOT-VIABLE).
  129 |     await expect(step).not.toContainText(/detect.*automatically/i);
  130 |     // Plain-language rule: no cookie/DevTools/session-token wording in the wizard.
  131 |     await expect(step).not.toContainText(/cookie|DevTools|session token/i);
  132 |   });
  133 | 
  134 |   test("AC2: install signal auto-advances to the sign-in step with no click", async ({
  135 |     page,
  136 |   }) => {
  137 |     await mockOutreachApi(page);
  138 |     await stubExtension(page, { installed: false, signedIn: false });
  139 |     await openWizard(page);
  140 |     await expect(page.getByTestId("wizard-step-install")).toBeVisible();
  141 | 
  142 |     await signalInstalled(page);
  143 | 
  144 |     await expect(page.getByTestId("wizard-step-signin")).toBeVisible();
  145 |     await expect(page.getByTestId("wizard-step-install")).toHaveCount(0);
  146 |   });
  147 | 
  148 |   test("AC3: signed-in probe response auto-advances to the connect step with no click", async ({
  149 |     page,
  150 |   }) => {
  151 |     await mockOutreachApi(page);
  152 |     await stubExtension(page, { installed: true, signedIn: false });
  153 |     await openWizard(page);
> 154 |     await expect(page.getByTestId("wizard-step-signin")).toBeVisible();
      |                                                          ^ Error: expect(locator).toBeVisible() failed
  155 | 
  156 |     // No click, no reload, no synthetic event — the capped backstop poll picks
  157 |     // the new probe answer up on its own within 2s.
  158 |     await signalSignedIn(page);
  159 | 
  160 |     await expect(page.getByTestId("wizard-step-connect")).toBeVisible({
  161 |       timeout: 10_000,
  162 |     });
  163 |   });
  164 | 
  165 |   test("AC4: returning to the tab re-triggers detection and advances, no reload", async ({
  166 |     page,
  167 |     context,
  168 |   }) => {
  169 |     await mockOutreachApi(page);
  170 |     await stubExtension(page, { installed: false, signedIn: false });
  171 |     await openWizard(page);
  172 |     await expect(page.getByTestId("wizard-step-install")).toBeVisible();
  173 | 
  174 |     // Real browser-level tab switch (CDP Page.bringToFront), not a synthetic
  175 |     // JS-dispatched visibilitychange.
  176 |     const other = await context.newPage();
  177 |     await other.goto("about:blank");
  178 |     await other.bringToFront();
  179 | 
  180 |     await page.evaluate(() => {
  181 |       (window as unknown as { __beamStub: { installed: boolean } }).__beamStub.installed =
  182 |         true;
  183 |       document.documentElement.dataset.beamExtension = "1";
  184 |     });
  185 | 
  186 |     const navigations: string[] = [];
  187 |     page.on("framenavigated", (f) => navigations.push(f.url()));
  188 | 
  189 |     await page.bringToFront();
  190 | 
  191 |     await expect(page.getByTestId("wizard-step-signin")).toBeVisible({
  192 |       timeout: 10_000,
  193 |     });
  194 |     expect(navigations).toHaveLength(0); // advanced without a page reload
  195 |     await other.close();
  196 |   });
  197 | 
  198 |   test("AC7 + AC8: full guided flow reaches Connected with no manual paste; ToS always shown", async ({
  199 |     page,
  200 |   }) => {
  201 |     await mockOutreachApi(page);
  202 |     await stubExtension(page, { installed: false, signedIn: false });
  203 |     await openWizard(page);
  204 | 
  205 |     await expect(page.getByTestId("wizard-step-install")).toBeVisible();
  206 |     await signalInstalled(page);
  207 |     await expect(page.getByTestId("wizard-step-signin")).toBeVisible();
  208 |     await signalSignedIn(page);
  209 |     await expect(page.getByTestId("wizard-step-connect")).toBeVisible({
  210 |       timeout: 10_000,
  211 |     });
  212 | 
  213 |     // AC8: ToS warning is present on the connect step.
  214 |     await expect(
  215 |       page
  216 |         .getByTestId("wizard-step-connect")
  217 |         .getByText(/against LinkedIn's Terms of Service/i)
  218 |     ).toBeVisible();
  219 | 
  220 |     await page.getByRole("button", { name: "Connect LinkedIn" }).click();
  221 |     await expect(page.getByTestId("wizard-connected")).toContainText(
  222 |       "Connected as Mock LinkedIn User"
  223 |     );
  224 |   });
  225 | 
  226 |   test("AC10 + AC8: already set up short-circuits to the connect step, ToS still shown", async ({
  227 |     page,
  228 |   }) => {
  229 |     await mockOutreachApi(page, true);
  230 |     await stubExtension(page, { installed: true, signedIn: true });
  231 |     await openWizard(page);
  232 | 
  233 |     await expect(page.getByTestId("wizard-step-connect")).toBeVisible();
  234 |     await expect(page.getByTestId("wizard-step-install")).toHaveCount(0);
  235 |     await expect(page.getByTestId("wizard-step-signin")).toHaveCount(0);
  236 |     await expect(
  237 |       page
  238 |         .getByTestId("wizard-step-connect")
  239 |         .getByText(/against LinkedIn's Terms of Service/i)
  240 |     ).toBeVisible();
  241 |   });
  242 | 
  243 |   test("AC11: reconnect uses the identical Step 4 flow as a first connect", async ({
  244 |     page,
  245 |   }) => {
  246 |     await mockOutreachApi(page, true);
  247 |     await stubExtension(page, { installed: true, signedIn: true });
  248 |     await openWizard(page);
  249 | 
  250 |     await expect(page.getByTestId("wizard-step-connect")).toBeVisible();
  251 |     await page.getByRole("button", { name: "Refresh connection" }).click();
  252 |     await expect(page.getByTestId("wizard-connected")).toContainText(
  253 |       "Connected as Mock LinkedIn User"
  254 |     );
```