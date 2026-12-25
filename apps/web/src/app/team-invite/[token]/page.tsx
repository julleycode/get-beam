"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useAuthSafe } from "@/lib/use-auth-safe";
import { ErrorBanner } from "@/components/error-banner";
import { Button } from "@/components/ui/button";

const HAS_CLERK = !!process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY;

/**
 * Public landing page for a team invite link (must stay out of /dashboard and
 * in middleware's public-route list — an invitee is usually signed out, and a
 * 302 to /sign-in before they see anything makes the link look broken).
 *
 * Uses useAuthSafe so the page still renders when Clerk keys are absent.
 */
export default function TeamInvitePage() {
  const params = useParams<{ token: string }>();
  const token = typeof params?.token === "string" ? params.token : "";
  const router = useRouter();
  const auth = useAuthSafe();
  const isSignedIn = HAS_CLERK ? auth.isSignedIn : !!api.getToken();

  const { data: preview, isLoading, isError, refetch } = useQuery({
    queryKey: ["team-invite-preview", token],
    queryFn: () => api.previewTeamInvite(token),
    enabled: !!token,
  });
  const [accepting, setAccepting] = useState(false);
  const [acceptError, setAcceptError] = useState<string | null>(null);
  const [mismatchEmail, setMismatchEmail] = useState<string | null>(null);

  async function handleAccept() {
    setAccepting(true);
    setAcceptError(null);
    setMismatchEmail(null);
    try {
      await api.acceptTeamInvite(token);
      // This preview was for a single-use invite that has now been redeemed.
      void refetch();
      router.replace("/dashboard");
    } catch (err) {
      const detail = (
        err as { detail?: { code?: string; invited_email_masked?: string } }
      ).detail;
      if (detail?.code === "email_mismatch") {
        setMismatchEmail(detail.invited_email_masked ?? null);
      } else {
        setAcceptError(
          err instanceof Error ? err.message : "Couldn't accept this invite."
        );
      }
      setAccepting(false);
    }
  }

  const shell = (children: React.ReactNode) => (
    <div className="flex min-h-screen items-center justify-center p-4">
      <div className="w-full max-w-sm rounded-2xl border bg-background p-6 text-center shadow-sm">
        {children}
      </div>
    </div>
  );

  if (isLoading || !auth.isLoaded) {
    return shell(<p className="text-sm text-muted-foreground">Loading…</p>);
  }

  if (isError) {
    return shell(<ErrorBanner message="Couldn't load this invite." onRetry={() => refetch()} />);
  }

  if (!preview || !preview.valid || preview.expired) {
    return shell(
      <>
        <h1 className="text-lg font-semibold text-foreground">
          This invite link is invalid or has expired
        </h1>
        <p className="mt-2 text-sm text-muted-foreground">
          Ask whoever invited you to send a fresh one.
        </p>
        <Button asChild variant="outline" size="sm" className="mt-5">
          <Link href="/">Go to Beam</Link>
        </Button>
      </>
    );
  }

  const owner = preview.owner_name ?? "Someone";
  const role = preview.role ?? "member";
  const redirect = encodeURIComponent(`/team-invite/${token}`);

  if (!isSignedIn) {
    return shell(
      <>
        <h1 className="text-lg font-semibold text-foreground">
          {owner} invited you to their Beam workspace as {role}
        </h1>
        {preview.invited_email_masked && (
          <p className="mt-2 text-sm text-muted-foreground">
            Invite sent to {preview.invited_email_masked} — sign in with that
            email to accept.
          </p>
        )}
        <div className="mt-5 flex flex-col gap-2">
          <Button asChild className="w-full">
            <Link href={`${HAS_CLERK ? "/sign-in" : "/login"}?redirect_url=${redirect}`}>
              Sign in to accept
            </Link>
          </Button>
          <Button asChild variant="outline" className="w-full">
            <Link href={`${HAS_CLERK ? "/sign-up" : "/signup"}?redirect_url=${redirect}`}>
              Create account
            </Link>
          </Button>
        </div>
      </>
    );
  }

  return shell(
    <>
      <h1 className="text-lg font-semibold text-foreground">
        {owner} invited you to their Beam workspace as {role}
      </h1>
      <p className="mt-2 text-sm text-muted-foreground">
        Accepting gives you {role === "viewer" ? "read-only" : "full"} access to
        all of their sites.
      </p>
      {mismatchEmail && (
        <p className="mt-4 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
          This invite was sent to {mismatchEmail}. Sign out and sign back in with
          that email to accept it.
        </p>
      )}
      {acceptError && (
        <p className="mt-4 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
          {acceptError}
        </p>
      )}
      <Button
        className="mt-5 w-full"
        onClick={handleAccept}
        disabled={accepting}
      >
        {accepting ? "Accepting…" : "Accept invite"}
      </Button>
    </>
  );
}
