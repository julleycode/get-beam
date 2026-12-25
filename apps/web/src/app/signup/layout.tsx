import type { Metadata } from "next";
import { Suspense, type ReactNode } from "react";

// Same as /login: keep the auth screen out of the index.
export const metadata: Metadata = {
  robots: { index: false, follow: true },
};

export default function SignupLayout({ children }: { children: ReactNode }) {
  return <Suspense fallback={null}>{children}</Suspense>;
}
