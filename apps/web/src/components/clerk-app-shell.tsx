"use client";

import type { ReactNode } from "react";
import { ClerkProvider } from "@clerk/nextjs";
import { ClerkTokenSync } from "@/components/clerk-token-sync";
import { SentryClerkUser } from "@/components/sentry-clerk-user";

const HAS_CLERK = !!process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY;
const PUBLISHABLE_KEY = process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY || "";

// Clerk's frontend API host is base64-encoded in the publishable key
// (`pk_live_<base64>`). Decode it only for routes that actually load Clerk,
// so public blog HTML does not advertise clerk.getbeam.fyi.
function clerkFrontendHost(publishableKey: string): string | null {
  try {
    const encoded = publishableKey.split("_")[2] || "";
    if (!encoded) return null;
    const decoded = atob(encoded).replace(/\$$/, "");
    return decoded || null;
  } catch {
    return null;
  }
}

function apiOrigin(): string | null {
  try {
    const raw = process.env.NEXT_PUBLIC_API_URL || "";
    return raw ? new URL(raw).origin : null;
  } catch {
    return null;
  }
}

/**
 * Clerk session wrapper for routes that call useAuth / <SignIn> / <SignUp>.
 * Kept off the root layout on purpose: @clerk/nextjs's server provider calls
 * headers()/auth() and that opts every route — including /blog — into dynamic
 * rendering, so a crawler waits on origin + the API on every hit.
 */
export function ClerkAppShell({ children }: { children: ReactNode }) {
  const clerkHost = HAS_CLERK ? clerkFrontendHost(PUBLISHABLE_KEY) : null;
  const api = apiOrigin();
  const hints = (
    <>
      {clerkHost && (
        <link rel="preconnect" href={`https://${clerkHost}`} crossOrigin="anonymous" />
      )}
      {api && <link rel="preconnect" href={api} crossOrigin="anonymous" />}
    </>
  );

  if (!HAS_CLERK) {
    return (
      <>
        {hints}
        {children}
      </>
    );
  }

  return (
    <ClerkProvider signInUrl="/sign-in" signUpUrl="/sign-up">
      {hints}
      <ClerkTokenSync />
      <SentryClerkUser />
      {children}
    </ClerkProvider>
  );
}
