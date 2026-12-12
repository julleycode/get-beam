# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: linkedin-connect-wizard.spec.ts >> LinkedIn connect wizard >> AC10 + AC8: already set up short-circuits to the connect step, ToS still shown
- Location: e2e/linkedin-connect-wizard.spec.ts:226:7

# Error details

```
Error: expect(locator).toBeVisible() failed

Locator: getByTestId('wizard-step-connect')
Expected: visible
Timeout: 5000ms
Error: element(s) not found

Call log:
  - Expect "toBeVisible" with timeout 5000ms
  - waiting for getByTestId('wizard-step-connect')

```

```yaml
- dialog "Reconnect LinkedIn":
  - heading "Reconnect LinkedIn" [level=2]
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
  154 |     await expect(page.getByTestId("wizard-step-signin")).toBeVisible();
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
> 233 |     await expect(page.getByTestId("wizard-step-connect")).toBeVisible();
      |                                                           ^ Error: expect(locator).toBeVisible() failed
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
  255 |   });
  256 | 
  257 |   test("AC12: manual form stays reachable from inside the wizard", async ({ page }) => {
  258 |     await mockOutreachApi(page);
  259 |     await stubExtension(page, { installed: true, signedIn: true });
  260 |     await openWizard(page);
  261 | 
  262 |     await page.getByRole("button", { name: /Use the manual option instead/i }).click();
  263 | 
  264 |     // Wizard closes and the advanced manual form is revealed on the page.
  265 |     await expect(page.getByTestId("wizard-progress")).toHaveCount(0);
  266 |     await expect(page.getByLabel(/LinkedIn login key/i)).toBeVisible();
  267 |   });
  268 | });
  269 | 
  270 | test.describe("LinkedIn connect wizard — unsupported browser", () => {
  271 |   test.use({
  272 |     userAgent:
  273 |       "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15",
  274 |   });
  275 | 
  276 |   test("AC9: Safari dead-ends to the manual form with no install CTA anywhere", async ({
  277 |     page,
  278 |   }) => {
  279 |     await mockOutreachApi(page);
  280 |     // No window.chrome stub at all — mirrors a real Firefox/Safari.
  281 |     await page.goto("/dashboard/social-accounts");
  282 |     await expect(
  283 |       page.getByText(/against LinkedIn's Terms of Service/i)
  284 |     ).toBeVisible({ timeout: 20_000 });
  285 | 
  286 |     // No wizard launcher, no install CTA, and the manual form is the only path.
  287 |     await expect(page.getByRole("button", { name: /^Connect LinkedIn$/ })).toHaveCount(0);
  288 |     await expect(page.getByText("Get the add-on")).toHaveCount(0);
  289 |     await expect(page.getByLabel(/LinkedIn login key/i)).toBeVisible();
  290 |   });
  291 | });
  292 | 
```