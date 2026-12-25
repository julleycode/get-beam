import * as Sentry from "@sentry/nextjs";

export async function register() {
  if (process.env.NEXT_RUNTIME === "nodejs" || process.env.NEXT_RUNTIME === "edge") {
    const { initSentry } = await import("./lib/sentry");
    initSentry();
  }
}

// Next.js 15 calls this for errors in server rendering and route handlers.
export const onRequestError = Sentry.captureRequestError;
