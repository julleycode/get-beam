// Browser start-up, loaded by Next.js 15. Off when NEXT_PUBLIC_SENTRY_DSN is unset.
import * as Sentry from "@sentry/nextjs";
import { initSentry } from "./lib/sentry";

initSentry();

export const onRouterTransitionStart = Sentry.captureRouterTransitionStart;
