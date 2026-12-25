import type { Metadata } from "next";
import localFont from "next/font/local";
import { cn } from "@/lib/utils";
import { OG_IMAGE, OG_IMAGE_HEIGHT, OG_IMAGE_WIDTH, SITE_URL } from "@/lib/blog-fetch";
import { Providers } from "./providers";
import "./globals.css";

// Stored in the repo: a production build failed when Google Fonts misbehaved.
const inter = localFont({
  src: "../fonts/inter-latin.woff2",
  weight: "100 900",
  variable: "--font-sans",
});
const fraunces = localFont({
  src: "../fonts/fraunces-latin.woff2",
  weight: "400 600",
  variable: "--font-serif",
  adjustFontFallback: "Times New Roman",
});
const dmMono = localFont({
  src: [
    { path: "../fonts/dm-mono-latin-400.woff2", weight: "400" },
    { path: "../fonts/dm-mono-latin-500.woff2", weight: "500" },
  ],
  variable: "--font-mono",
});

// Social-card defaults for every App Router page. Without these, any route
// outside /blog (e.g. /pricing) shared on LinkedIn/Facebook/X previews as a
// bare title with no image, because the static landing page's OG tags live in
// public/beam/index.html and only cover "/".
//
// Next merges metadata SHALLOWLY: a child that exports its own `openGraph`
// REPLACES this object rather than extending it. Any page setting openGraph
// must therefore repeat `images` itself — see blog/page.tsx and blog/tag.
const OG_DESCRIPTION = "See who visits your site. Reach out on their turf.";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: "Beam",
  description: OG_DESCRIPTION,
  openGraph: {
    type: "website",
    siteName: "Beam",
    title: "Beam — see who's into you. say hi back.",
    description: OG_DESCRIPTION,
    url: SITE_URL,
    images: [{ url: OG_IMAGE, width: OG_IMAGE_WIDTH, height: OG_IMAGE_HEIGHT }],
  },
  twitter: {
    card: "summary_large_image",
    title: "Beam — see who's into you. say hi back.",
    description: OG_DESCRIPTION,
    images: [OG_IMAGE],
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  // ClerkProvider is NOT here. Its server wrapper calls headers()/auth() and
  // that forced every route, including /blog, to render dynamically — crawlers
  // then waited on origin and the API on every hit (the October 2026 5xx
  // pattern). Auth routes mount Clerk via ClerkAppShell instead.
  return (
    <html lang="en">
      <body className={cn(inter.variable, fraunces.variable, dmMono.variable, "font-sans antialiased")}>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
