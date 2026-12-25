# Beam website on Cloudflare

The website and dashboard run as one Worker, `beam-web`, built with
`@opennextjs/cloudflare`. The API is a separate Worker:
[`infra/cloudflare/beam-api/README.md`](../../infra/cloudflare/beam-api/README.md).

**The API goes first.** The website starts with an empty cache, so while the API
is down every blog page fails. The deploy script refuses to run until
`https://api.getbeam.fyi` returns blog posts.

**Do not redeploy the Vercel production site.** `vercel.json` stops `main` from
deploying there. The live site runs Next.js 14 and shows the blog only from its
cache, because the API is down. Next.js 15 names cache entries differently, so a
new deployment would start empty and every blog page would fail.

## Go live

Run everything from `apps/web`, or use the GitHub workflow "Cloudflare web". The
workflow needs the repository secret `CLOUDFLARE_API_TOKEN` (Workers Scripts Edit,
Workers R2 Storage Edit, Zone Read on `getbeam.fyi`) and the repository variable
`NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY`.

1. **Log in:** `npm ci && npx wrangler login`
2. **Set the secrets.** Copy each value from the Vercel project's settings:

   ```sh
   npx wrangler secret put CLERK_SECRET_KEY
   npx wrangler secret put BEAM_FETCH_BEACON_SECRET   # same value as on the API
   npx wrangler secret put BEAM_SITE_ID
   ```

   If Vercel also has Sentry variables, set `SENTRY_DSN` the same way.
3. **Deploy:** `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY=pk_live_... scripts/cloudflare-deploy.sh`
4. **Check it** on the address the deploy prints:
   `scripts/cloudflare-smoke.sh https://beam-web.<subdomain>.workers.dev`.
   Sign-in cannot be tested there: the live Clerk key only works on `getbeam.fyi`.
5. **Move the domain.** In the Cloudflare dashboard open `beam-web`, Settings,
   Domains & Routes. Add `getbeam.fyi` and `www.getbeam.fyi`, and let it replace
   the records that point at Vercel. Write the old records down first.
6. **Check again:** `scripts/cloudflare-smoke.sh https://getbeam.fyi`, then sign in
   and open the dashboard.

**Way back:** remove the two domains from the Worker and restore the old DNS
records. Keep the Vercel project until the new site has run for a week.

## Traffic numbers

Vercel Analytics is gone. Turn on Web Analytics for `getbeam.fyi` in the
Cloudflare dashboard; it needs no code.

## Local

`npx opennextjs-cloudflare build && npx wrangler dev` runs the real Workers
runtime. `npm run dev` still works for everyday changes.
