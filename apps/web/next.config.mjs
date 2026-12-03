import { withSentryConfig } from "@sentry/nextjs/config";

/** Source map upload runs only when the auth token is present. */
const sentryAuthToken = process.env.SENTRY_AUTH_TOKEN;

/** @type {import('next').NextConfig} */
const nextConfig = {
  experimental: {
    missingSuspenseWithCSRBailout: false,
    // Next.js 14 does not load instrumentation.ts unless this is on.
    instrumentationHook: true,
  },
  // Canonical host is https://getbeam.fyi (non-www), matching robots.txt Host and
  // the homepage canonical. These run at the edge, including for static files the
  // middleware matcher skips. Permanent = 308. Preview hosts are left alone.
  // Mirrors canonicalRedirectTarget() in src/lib/canonical-host.ts.
  async redirects() {
    return [
      {
        source: "/:path*",
        has: [{ type: "host", value: "www.getbeam.fyi" }],
        destination: "https://getbeam.fyi/:path*",
        permanent: true,
      },
      {
        source: "/:path*",
        has: [
          { type: "host", value: "getbeam.fyi" },
          { type: "header", key: "x-forwarded-proto", value: "http" },
        ],
        destination: "https://getbeam.fyi/:path*",
        permanent: true,
      },
    ];
  },
  async rewrites() {
    return {
      // Serve the static Beam marketing landing page at the root.
      beforeFiles: [
        { source: "/", destination: "/beam/index.html" },
        { source: "/onboarding", destination: "/beam/onboarding.html" },
      ],
    };
  },
};

export default withSentryConfig(nextConfig, {
  org: process.env.SENTRY_ORG,
  project: process.env.SENTRY_PROJECT,
  authToken: sentryAuthToken,
  silent: true,
  // The build plugin's own telemetry is separate from app errors. Leave it off.
  telemetry: false,
  sourcemaps: {
    disable: !sentryAuthToken,
  },
  release: {
    // Creating a release calls Sentry. Skip that unless upload is configured.
    create: Boolean(sentryAuthToken),
  },
  errorHandler(error) {
    console.warn("[sentry] source map upload skipped:", error);
  },
  webpack: {
    treeshake: {
      removeDebugLogging: true,
    },
  },
});
