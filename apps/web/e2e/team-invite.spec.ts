import { expect, test, type Route } from "@playwright/test";

test.use({ storageState: { cookies: [], origins: [] } });

function respond(route: Route, json: unknown, status = 200) {
  return route.fulfill({
    status,
    json,
    headers: { "access-control-allow-origin": route.request().headers().origin ?? "*" },
  });
}

test("a signed-out invitee can retry an outage and return after login", async ({ page }) => {
  const invitePath = "/team-invite/preview-test-token";
  let previewUnavailable = true;
  await page.route("**/api/v1/team/invites/preview-test-token/preview", (route) =>
    previewUnavailable
      ? respond(route, { detail: "Temporary outage" }, 500)
      : respond(route, {
          valid: true,
          expired: false,
          owner_name: "Test Owner",
          role: "viewer",
          invited_email_masked: "i***@example.com",
        })
  );
  await page.route("**/api/v1/auth/login", (route) =>
    respond(route, { access_token: "local-browser-test-token" })
  );

  await page.goto(invitePath);
  await expect(page.getByText("Couldn't load this invite.")).toBeVisible();
  await expect(page.getByText("This invite link is invalid or has expired")).toBeHidden();

  previewUnavailable = false;
  await page.getByRole("button", { name: "Retry" }).click();
  await expect(page.getByRole("heading", { name: /Test Owner invited you/ })).toBeVisible();
  await expect(page.getByRole("button", { name: "Accept invite" })).toBeHidden();

  await page.getByRole("link", { name: "Sign in to accept" }).click();
  await page.getByLabel("Email").fill("invitee@example.com");
  await page.getByLabel("Password").fill("local-browser-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();

  await expect(page).toHaveURL(invitePath);
  await expect(page.getByRole("button", { name: "Accept invite" })).toBeVisible();
});
