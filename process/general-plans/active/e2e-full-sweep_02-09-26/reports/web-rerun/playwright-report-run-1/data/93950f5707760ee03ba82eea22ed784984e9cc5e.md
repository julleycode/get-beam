# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: linkedin-connect-wizard.spec.ts >> LinkedIn connect wizard >> AC12: manual form stays reachable from inside the wizard
- Location: e2e/linkedin-connect-wizard.spec.ts:257:7

# Error details

```
Test timeout of 60000ms exceeded.
```

```
Error: locator.click: Test timeout of 60000ms exceeded.
Call log:
  - waiting for getByRole('button', { name: /Use the manual option instead/i })

```

# Page snapshot

```yaml
- generic:
  - generic:
    - complementary:
      - generic:
        - heading [level=1]: Beam
        - paragraph: demo@getbeam.fyi
      - navigation:
        - paragraph: Track
        - link:
          - /url: /dashboard
          - text: Overview
        - link:
          - /url: /dashboard/visitors
          - text: Visitors
        - link:
          - /url: /dashboard/agents
          - text: Agents
        - link:
          - /url: /dashboard/contacts
          - text: Imported Contacts
        - link:
          - /url: /dashboard/segments
          - text: Segments
        - link:
          - /url: /dashboard/campaigns
          - text: Campaigns
        - link:
          - /url: /dashboard/outcomes
          - text: Outcomes
        - link:
          - /url: /dashboard/connectors
          - text: Connectors
        - paragraph: Engage
        - link:
          - /url: /dashboard/feed
          - text: Feed
        - link:
          - /url: /dashboard/drafts
          - text: Drafts
        - link:
          - /url: /dashboard/social-accounts
          - text: Social Accounts
        - link:
          - /url: /dashboard/feature-board
          - text: Feature Board
        - link:
          - /url: /dashboard/referrals
          - text: Referrals
        - link:
          - /url: /dashboard/team
          - text: Team
        - link:
          - /url: /dashboard/billing
          - text: Billing
      - link:
        - /url: /dashboard/billing
        - generic:
          - generic: Free plan
          - generic: 0 / 10
      - button: Help / Replay tour
      - button: Sign out
    - generic:
      - main:
        - generic:
          - heading [level=1]:
            - text: Connected Accounts
            - generic:
              - button
          - paragraph: No accounts connected yet. Connect one below.
          - generic:
            - heading [level=2]: Connect a Platform
            - generic:
              - button:
                - generic: T
                - generic:
                  - paragraph: Twitter / X
                  - paragraph: Click to connect
              - button:
                - generic: F
                - generic:
                  - paragraph: Facebook
                  - paragraph: Click to connect
              - button:
                - generic: I
                - generic:
                  - paragraph: Instagram
                  - paragraph: Click to connect
              - button:
                - generic: L
                - generic:
                  - paragraph: LinkedIn
                  - paragraph: Click to connect
              - button:
                - generic: T
                - generic:
                  - paragraph: TikTok
                  - paragraph: Click to connect
          - generic:
            - generic:
              - heading [level=3]:
                - text: LinkedIn outreach
                - generic: Advanced
            - generic:
              - paragraph: Lets Beam send real LinkedIn connection requests from your account for a campaign's LinkedIn step. Your login key is stored encrypted in the outreach service. Beam never keeps a copy and never shows it again.
              - generic:
                - strong: "Warning:"
                - text: automating LinkedIn is against LinkedIn's Terms of Service and can get your account restricted or banned. Use a low daily volume and only with accounts you're willing to risk.
              - generic:
                - paragraph: Guided setup (about a minute)
                - paragraph: Walks you through it step by step. No copying anything by hand.
                - button: Connect LinkedIn
              - group:
                - generic: "Advanced: paste your login key manually"
                - generic:
                  - generic:
                    - generic: LinkedIn login key (the "li_at" cookie)
                    - textbox:
                      - /placeholder: "Looks like: AQEDAxxxxxxxxxxxxxxx…"
                    - group:
                      - generic: How to find your login key (about 1 minute)
                  - group:
                    - generic: Browser details (filled in automatically)
                  - button [disabled]: Enable LinkedIn outreach
  - alert
  - dialog [ref=e2]:
    - heading "Connect LinkedIn" [level=2] [ref=e4]
    - generic [ref=e5]:
      - generic [ref=e6]: Browser
      - generic [ref=e14]:
        - generic [ref=e15]: "2"
        - generic [ref=e16]: Install
      - generic [ref=e19]:
        - generic [ref=e20]: "3"
        - generic [ref=e21]: Sign in
      - generic [ref=e24]:
        - generic [ref=e25]: "4"
        - generic [ref=e26]: Connect
    - generic [ref=e27]:
      - paragraph [ref=e28]: Add the Beam browser add-on. It connects LinkedIn in one click, so you never have to copy anything by hand.
      - generic [ref=e29]:
        - paragraph [ref=e30]: What the add-on can see
        - paragraph [ref=e31]: Only your LinkedIn sign-in for linkedin.com, so Beam can send connection requests on your behalf.
        - paragraph [ref=e32]: What it does not do
        - paragraph [ref=e33]: It doesn't look at any other site you visit, it never posts anything on its own, and Beam doesn't keep a copy of your raw LinkedIn sign-in.
      - generic [ref=e34]:
        - button "Get the add-on" [active] [ref=e35] [cursor=pointer]
        - button "I've installed it" [ref=e36] [cursor=pointer]
      - paragraph [ref=e37]: "\"Get the add-on\" opens the Chrome Web Store in a new tab. Once it's added, come back here and click \"I've installed it\" to refresh this page so Beam can see it."
      - button "Rather not install anything? Use the manual option" [ref=e38] [cursor=pointer]
    - button "Close" [ref=e39] [cursor=pointer]
```

# Test source

```ts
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
  255 |   });
  256 | 
  257 |   test("AC12: manual form stays reachable from inside the wizard", async ({ page }) => {
  258 |     await mockOutreachApi(page);
  259 |     await stubExtension(page, { installed: true, signedIn: true });
  260 |     await openWizard(page);
  261 | 
> 262 |     await page.getByRole("button", { name: /Use the manual option instead/i }).click();
      |                                                                                ^ Error: locator.click: Test timeout of 60000ms exceeded.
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