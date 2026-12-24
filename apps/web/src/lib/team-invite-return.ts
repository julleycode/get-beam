export function getTeamInviteReturnPath(redirect: string | null): string | null {
  // Only return to an invite on this origin after local sign-in or sign-up.
  return redirect && /^\/team-invite\/[A-Za-z0-9_-]+$/.test(redirect) ? redirect : null;
}
