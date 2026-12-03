import type { Metadata } from "next";
import type { ReactNode } from "react";

// /login is a client page (and, with Clerk, a bounce to /sign-in). noindex
// has to live on this server layout. Middleware also sends X-Robots-Tag.
export const metadata: Metadata = {
  robots: { index: false, follow: true },
};

export default function LoginLayout({ children }: { children: ReactNode }) {
  return <>{children}</>;
}
