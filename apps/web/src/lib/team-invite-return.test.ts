import { expect, it } from "vitest";
import { getTeamInviteReturnPath } from "./team-invite-return";

it("returns a local invite path after authentication", () => {
  expect(getTeamInviteReturnPath("/team-invite/abc_-123")).toBe("/team-invite/abc_-123");
});

it.each([
  null,
  "/dashboard",
  "https://example.com/team-invite/abc",
  "//example.com/team-invite/abc",
  "/team-invite/../login",
  "/team-invite/abc?redirect_url=//example.com",
])("rejects a redirect outside the local invite route (%s)", (redirect) => {
  expect(getTeamInviteReturnPath(redirect)).toBeNull();
});
