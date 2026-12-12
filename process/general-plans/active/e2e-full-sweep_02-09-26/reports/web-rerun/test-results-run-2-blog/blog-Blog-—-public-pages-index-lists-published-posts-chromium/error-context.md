# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: blog.spec.ts >> Blog — public pages >> index lists published posts
- Location: e2e/blog.spec.ts:54:7

# Error details

```
Error: expect(locator).toBeVisible() failed

Locator: getByRole('link', { name: 'E2E Public Post 1788308260691' })
Expected: visible
Timeout: 15000ms
Error: element(s) not found

Call log:
  - Expect "toBeVisible" with timeout 15000ms
  - waiting for getByRole('link', { name: 'E2E Public Post 1788308260691' })

```

```yaml
- banner:
  - link "Beam Blog":
    - /url: /blog
  - link "Try Beam":
    - /url: /
- main:
  - heading "Blog" [level=1]
  - paragraph: Turning anonymous website traffic into pipeline.
  - list:
    - listitem:
      - article:
        - link "E2E Public Post 1788305890588 September 2, 2026 1 min read":
          - /url: /blog/e2e-public-post-1788305890588
          - heading "E2E Public Post 1788305890588" [level=2]
          - time: September 2, 2026
          - text: 1 min read
- contentinfo: © Beam. Visitor identification & retargeting for indie makers.
- alert
```

# Test source

```ts
  1   | import { test, expect, type APIRequestContext } from "@playwright/test";
  2   | 
  3   | const API_BASE = "http://localhost:8000";
  4   | const ADMIN_EMAIL = "admin@getbeam.fyi";
  5   | const ADMIN_PASSWORD = "password123";
  6   | 
  7   | // ─── Helpers ───────────────────────────────────────────────
  8   | 
  9   | /** Log in as the seeded admin user and return a bearer token. */
  10  | async function getAdminToken(request: APIRequestContext): Promise<string> {
  11  |   const res = await request.post(`${API_BASE}/api/v1/auth/login`, {
  12  |     data: { email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
  13  |   });
  14  |   expect(res.ok(), "admin login should succeed (is the admin user seeded?)").toBeTruthy();
  15  |   const { access_token } = await res.json();
  16  |   expect(access_token).toBeTruthy();
  17  |   return access_token;
  18  | }
  19  | 
  20  | /** Create + publish a post via the admin API. Returns its slug. */
  21  | async function createPublishedPost(
  22  |   request: APIRequestContext,
  23  |   token: string,
  24  |   title: string,
  25  |   body: string
  26  | ): Promise<string> {
  27  |   const create = await request.post(`${API_BASE}/api/v1/blog/posts`, {
  28  |     headers: { Authorization: `Bearer ${token}` },
  29  |     data: { title, body_markdown: body },
  30  |   });
  31  |   expect(create.ok(), "create draft should succeed").toBeTruthy();
  32  |   const post = await create.json();
  33  |   const pub = await request.post(
  34  |     `${API_BASE}/api/v1/blog/posts/${post.id}/publish`,
  35  |     { headers: { Authorization: `Bearer ${token}` } }
  36  |   );
  37  |   expect(pub.ok(), "publish should succeed").toBeTruthy();
  38  |   return post.slug;
  39  | }
  40  | 
  41  | // ─── Public blog ───────────────────────────────────────────
  42  | 
  43  | test.describe("Blog — public pages", () => {
  44  |   let slug: string;
  45  |   let title: string;
  46  |   const body = "Automated e2e body paragraph for the public blog post.";
  47  | 
  48  |   test.beforeAll(async ({ request }) => {
  49  |     const token = await getAdminToken(request);
  50  |     title = `E2E Public Post ${Date.now()}`;
  51  |     slug = await createPublishedPost(request, token, title, body);
  52  |   });
  53  | 
  54  |   test("index lists published posts", async ({ page }) => {
  55  |     await page.goto("/blog");
  56  |     await expect(
  57  |       page.getByRole("heading", { name: "Blog", level: 1 })
  58  |     ).toBeVisible({ timeout: 15_000 });
> 59  |     await expect(page.getByRole("link", { name: title })).toBeVisible({
      |                                                           ^ Error: expect(locator).toBeVisible() failed
  60  |       timeout: 15_000,
  61  |     });
  62  |   });
  63  | 
  64  |   test("post page renders title and body", async ({ page }) => {
  65  |     await page.goto(`/blog/${slug}`);
  66  |     await expect(
  67  |       page.getByRole("heading", { name: title, level: 1 })
  68  |     ).toBeVisible({ timeout: 15_000 });
  69  |     await expect(page.getByText(body)).toBeVisible({ timeout: 15_000 });
  70  |   });
  71  | 
  72  |   test("unknown slug 404s", async ({ page }) => {
  73  |     const res = await page.goto("/blog/this-slug-does-not-exist");
  74  |     expect(res?.status()).toBe(404);
  75  |   });
  76  | 
  77  |   test("tag hub page filters posts by tag", async ({ page, request }) => {
  78  |     const token = await getAdminToken(request);
  79  |     const ts = Date.now();
  80  |     const tag = `e2e-tag-${ts}`;
  81  |     const created = await request.post(`${API_BASE}/api/v1/blog/posts`, {
  82  |       headers: { Authorization: `Bearer ${token}` },
  83  |       data: { title: `Tagged Post ${ts}`, tags: [tag], body_markdown: "Body." },
  84  |     });
  85  |     const post = await created.json();
  86  |     await request.post(`${API_BASE}/api/v1/blog/posts/${post.id}/publish`, {
  87  |       headers: { Authorization: `Bearer ${token}` },
  88  |     });
  89  | 
  90  |     await page.goto(`/blog/tag/${tag}`);
  91  |     await expect(page.getByRole("heading", { level: 1 })).toContainText(tag, {
  92  |       timeout: 15_000,
  93  |     });
  94  |     await expect(
  95  |       page.getByRole("link", { name: `Tagged Post ${ts}` })
  96  |     ).toBeVisible({ timeout: 15_000 });
  97  |   });
  98  | });
  99  | 
  100 | // ─── Admin editor ──────────────────────────────────────────
  101 | 
  102 | test.describe("Blog — admin editor", () => {
  103 |   // The shared storageState is the non-admin demo user; blog admin routes are
  104 |   // require_admin-gated. Start clean and inject an admin token instead.
  105 |   test.use({ storageState: { cookies: [], origins: [] } });
  106 | 
  107 |   test("create draft, publish, appears on public blog", async ({
  108 |     page,
  109 |     request,
  110 |   }) => {
  111 |     test.slow();
  112 |     const token = await getAdminToken(request);
  113 |     const title = `E2E Admin Post ${Date.now()}`;
  114 | 
  115 |     // Seed the admin token into the app's localStorage (legacy JWT auth path —
  116 |     // Clerk is disabled in E2E).
  117 |     await page.goto("/");
  118 |     await page.evaluate((t) => {
  119 |       localStorage.setItem("auth_token", t);
  120 |       // Suppress the first-run tour — its modal overlay blocks editor clicks.
  121 |       localStorage.setItem("beam_tour_done_v1", "1");
  122 |     }, token);
  123 | 
  124 |     // Create a draft through the editor UI.
  125 |     await page.goto("/dashboard/blog/new");
  126 |     await page.fill("input#title", title);
  127 |     await page.fill("textarea#body", `Admin-created body for ${title}.`);
  128 |     await page.getByRole("button", { name: "Create draft" }).click();
  129 | 
  130 |     // Redirected to the admin list; the new post shows as a draft.
  131 |     await expect(page).toHaveURL(/\/dashboard\/blog$/, { timeout: 15_000 });
  132 |     const row = page.getByRole("listitem").filter({ hasText: title });
  133 |     await expect(row).toBeVisible({ timeout: 15_000 });
  134 |     await expect(row.getByText("Draft")).toBeVisible({ timeout: 15_000 });
  135 | 
  136 |     // Publish it.
  137 |     await row.getByRole("button", { name: "Publish", exact: true }).click();
  138 |     await expect(row.getByText("Published")).toBeVisible({ timeout: 15_000 });
  139 | 
  140 |     // Now visible on the public blog (dev mode → no ISR cache lag).
  141 |     await page.goto("/blog");
  142 |     await expect(page.getByRole("link", { name: title })).toBeVisible({
  143 |       timeout: 15_000,
  144 |     });
  145 |   });
  146 | 
  147 |   test("SEO assistant scores the post as you write", async ({ page, request }) => {
  148 |     const token = await getAdminToken(request);
  149 |     await page.goto("/");
  150 |     await page.evaluate((t) => {
  151 |       localStorage.setItem("auth_token", t);
  152 |       // Suppress the first-run tour — its modal overlay blocks editor clicks.
  153 |       localStorage.setItem("beam_tour_done_v1", "1");
  154 |     }, token);
  155 |     await page.goto("/dashboard/blog/new");
  156 | 
  157 |     // Empty editor → poor score.
  158 |     await expect(page.getByText("SEO score")).toBeVisible({ timeout: 15_000 });
  159 |     await expect(page.getByText("Needs work")).toBeVisible({ timeout: 15_000 });
```