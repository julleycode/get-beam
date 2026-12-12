# Env keys & secrets — handover map

Last audited: 2026-08-28.

**The rule this document exists to enforce:** a credential is *never* stored only
in a deploy target (Cloudflare `wrangler secret`, Railway, Vercel). It is always
**declared as an empty placeholder in the root env template first**, with a
comment naming every place the real value must be set. Otherwise a new maintainer
has no way to know the key exists.

Before 2026-08-28 that rule was broken in one place: `BEAM_FETCH_BEACON_SECRET`
lived only in a `wrangler.toml` comment and in the web template — the API side had
no declaration at all. 42 other credentials existed only inside
`apps/api/config.py`. All 43 are now in the root template's handover block.

---

## The five surfaces

| Surface | File / place | Who reads it |
|---|---|---|
| Local API | repo-root env file (copy of the root template) | `apps/api/config.py` (pydantic-settings) |
| Local web | `apps/web/` local env file (copy of the web template) | Next.js dev server |
| Prod API | **Railway** → service `retarget-agent` → Variables | FastAPI container |
| Prod web | **Vercel** → project `retarget-agent` → Environment Variables | Next.js + Edge middleware |
| Edge workers | **Cloudflare** — `wrangler secret put` (Worker) / `wrangler pages secret put` (Pages) | `infra/cloudflare/*/worker.js` |

Non-secret worker config (`BEAM_API_BASE`, `BEAM_SITE_ID`, `BEAM_AGENT_GATE`,
`BEAM_FULL_LOG`) stays in `[vars]` inside `wrangler.toml` — those are committed on
purpose and are not credentials.

---

## Cross-surface secrets (must match byte-for-byte)

| Key | Local | Railway | Vercel | Cloudflare |
|---|---|---|---|---|
| `BEAM_FETCH_BEACON_SECRET` | yes | yes | yes | yes — Worker `beam-agent-beacon-splittrip` **and** Pages `beam-lab` |
| `CLERK_SECRET_KEY` | yes | yes | yes | — |
| `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` | yes (web) | — | yes | — |

`BEAM_FETCH_BEACON_SECRET` set-commands:

```bash
npx wrangler secret put BEAM_FETCH_BEACON_SECRET --env splittrip
```

```bash
npx wrangler pages secret put BEAM_FETCH_BEACON_SECRET --project-name beam-lab
```

A mismatch on any one of the five copies produces a silent `401` on every beacon,
with nothing on the dashboard explaining it. The repo-root env file is the source
of truth.

---

## API-side credentials by group

Every key below is declared in the root env template. Blank = that feature is
skipped; none are required to boot locally. Set the same key on Railway to enable
it in production.

| Group | Keys | Notes |
|---|---|---|
| Core / crypto | `APP_SECRET_KEY`, `ENCRYPTION_KEY`, `TOKEN_ENCRYPTION_KEY`, `PII_ENCRYPTION_KEY`, `PII_HMAC_KEY` | The last four are **required** when `APP_ENV=production` — startup fails fast without them. Rotating `PII_HMAC_KEY` orphans every blind index; needs a backfill plan. |
| Database | `DATABASE_URL`, `POSTGRES_*`, `REDIS_URL`, `CELERY_*` | WARNING: the repo-root `DATABASE_URL` points at **Supabase PROD**. Pin `DATABASE_URL` to `localhost:5433` in the command environment before any alembic or DB script. |
| Supabase | `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_STORAGE_BUCKET` | project `retarget-agent` / ref `hylcleqxlkdblibpdhhm`. service_role bypasses RLS — API-side only, never the browser. |
| Auth | `CLERK_SECRET_KEY`, `CLERK_PUBLISHABLE_KEY` | The repo-root file holds a `sk_test` key; the live key exists only on Railway. |
| AI | `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `ANTHROPIC_API_KEY` | Gemini is primary. OpenRouter is the paid social-reply fallback. Anthropic is legacy (public demo draft only). |
| Email | `SENDGRID_API_KEY`, `SENDGRID_WEBHOOK_SECRET`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `RESEND_API_KEY` | Resend deprecated. Google pair = Connect-Gmail send. |
| Identity graph | `RB2B_API_KEY`, `LEADPIPE_API_KEY`, `LEADPIPE_WEBHOOK_SECRET`, `CAPTURIFY_API_KEY`, `CAPTURIFY_PIXEL_ID`, `FULLCONTACT_API_KEY`, `FULLCONTACT_PIXEL_ID`, `CUSTOMERS_AI_PIXEL_ID` | Each has a matching `*_ENABLED` flag in `config.py`. |
| Enrichment | `PEOPLE_DATA_LABS_API_KEY`, `PROXYCURL_API_KEY`, `IPINFO_TOKEN`, `HUNTER_API_KEY`, `APOLLO_API_KEY`, `TWITTERAPI_IO_API_KEY`, `MAXMIND_LICENSE_KEY`, `OSINT_INDUSTRIES_API_KEY` | All budget-capped and waterfall-gated. |
| GitHub | `GITHUB_TOKEN`, `GITHUB_OSINT_TOKEN` | Fine-grained PAT, read-only scope. |
| Ad channels | `META_ADS_CLIENT_ID/_SECRET`, `GOOGLE_ADS_CLIENT_ID/_SECRET`, `GOOGLE_ADS_DEVELOPER_TOKEN`, `LINKEDIN_ADS_CLIENT_ID/_SECRET` | Gated behind `AD_AUDIENCES_ENABLED` (default false). Each needs its redirect URI registered with the provider. |
| CRM | `HUBSPOT_*`, `SALESFORCE_*`, `PIPEDRIVE_*`, `SHOPIFY_API_KEY/_SECRET` | OAuth app pairs. |
| Social OAuth | `TWITTER_CLIENT_ID/_SECRET`, `TWITTER_BEARER_TOKEN`, `LINKEDIN_CLIENT_ID/_SECRET`, `FACEBOOK_APP_ID/_SECRET`, `INSTAGRAM_APP_ID/_SECRET`, `TIKTOK_CLIENT_KEY/_SECRET`, `PHANTOMMM_API_KEY` | |
| Browser cookie jars | `LINKEDIN_BROWSER_COOKIES_B64`, `TWITTER_BROWSER_COOKIES_B64`, `TIKTOK_BROWSER_COOKIES_B64`, `GHUNT_COOKIES_B64` | **Top-tier secrets** — live session cookies = full account access. Rotate by re-exporting the jar. Never commit a filled value. |
| Billing | `GUMROAD_WEBHOOK_SECRET`, `GUMROAD_SELLER_ID`, `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, `LEMONSQUEEZY_API_KEY/_STORE_ID/_WEBHOOK_SECRET` | Gumroad is the active MoR; Stripe + Lemon Squeezy are legacy. |

Non-secret tuning settings (sweep intervals, thresholds, feature flags — roughly
240 of them) all have safe defaults in `apps/api/config.py` and only need to be
set when overriding. They are deliberately **not** all mirrored into the template;
`config.py` is their documentation.

---

## Web-side (local web env file → Vercel)

`NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY`,
`NEXT_PUBLIC_CLERK_SIGN_IN_URL`, `NEXT_PUBLIC_CLERK_SIGN_UP_URL`,
`NEXT_PUBLIC_SITE_URL`, `CLERK_SECRET_KEY`, `BEAM_API_BASE`, `BEAM_SITE_ID`,
`BEAM_FETCH_BEACON_SECRET`.

WARNING: anything prefixed `NEXT_PUBLIC_` ships to the browser. Never put a secret
there.

WARNING: the local web env file currently points `NEXT_PUBLIC_API_URL` at the
**prod Railway API**, so local dev and Playwright e2e talk to production. This
presents as a fake CORS/auth failure. Point it at `http://localhost:8000` for
local work.

---

## Drift check

Run before any handover or release. It lists credential-shaped settings that
`config.py` can read but the root template never declares — the exact failure this
document exists to prevent:

```bash
bash scripts/check-env-drift.sh
```

Empty output = no drift. Any line printed is a credential a new maintainer cannot
discover; add it to the template's handover block before shipping.

## Known dead / fixed keys

- `FARBLLED_GRAPH_WRITE_GUARD_ENABLED` / `FARBLLED_FINGERPRINT_GATE_ENABLED` —
  typo (triple `L`) in the template; the real settings are `FARBLED_*`. Both flags
  were silently inert. Fixed 2026-08-28.
- `PIXEL_BASE_URL` — read by nothing in `apps/api`. Commented out, kept for history.
