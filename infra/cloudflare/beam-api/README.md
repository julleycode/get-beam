# Beam API on Cloudflare

One Worker forwards every request to one always-on container. The container
runs the existing FastAPI app and a private Redis. The database stays on
Supabase.

**Nothing here changes the database schema or DNS.** Both are done by hand, and
each has its own approval step below.

## Before you start

- Workers Paid plan, Docker running, Node 22.19 or newer.
- The `railway` CLI, logged in and linked, for copying secrets.
- An 8 GB Apple-silicon Mac should not build the image: it is an amd64 image with
  Chromium inside. Use the GitHub workflow "Cloudflare API" for steps 4 and 6.
  It needs the repository secret `CLOUDFLARE_API_TOKEN` with these permissions:
  Containers Edit, Workers Scripts Edit, and Zone Read on `getbeam.fyi`.

## Go live

Run everything from this folder.

**1. Log in and check the build.**

```sh
npm ci
npx wrangler login
scripts/deploy.sh --dry-run    # builds the image; skip it if you use the workflow
```

Every script that writes to Cloudflare first checks that your login owns
`getbeam.fyi`, and stops if it does not.

**2. Back up the database, then see what will happen at first start.**

Take the backup in the Supabase dashboard. Then run these read-only queries in
its SQL editor:

```sql
-- Visitors waiting for identification. Each run takes up to 20 per site, every
-- 30 minutes, up to the site's daily budget. This spends provider credits.
select s.site_id, count(*) from visitors v join sites s using (site_id)
where s.auto_identify_enabled and s.tracking_enabled
  and v.identity_status in ('anonymous', 'candidate') and not v.do_not_resolve
group by 1 order by 2 desc;

-- Emails to owners about expired social logins. Repeats every 24 hours until
-- they reconnect.
select count(*) from social_accounts
where is_active and outreach_connection_id is null and refresh_token is null
  and token_expires_at <= now() + interval '7 days';

-- Overdue blog posts. All of them are published about a minute after the start.
select title, scheduled_for from blog_posts
where status = 'scheduled' and scheduled_for <= now();
```

If a number is a surprise, deal with it before step 6. For example, turn off
auto-identify for a site, or move a post back to draft.

**3. APPROVAL 1: change the production database.**

If production is still at `d3f8a2c61b47` (last checked 2026-11-14), 16 migrations
are waiting, up to `b3d9e6a2f174`. They only add things. The first command shows
where production really is. From the repository root, with the production
`DATABASE_URL` set in your shell:

```sh
python -m alembic -c apps/api/alembic.ini current
ALEMBIC_ALLOW_REMOTE=1 python -m alembic -c apps/api/alembic.ini upgrade head
```

**4. Create the Worker with the API switched off.**

```sh
scripts/deploy.sh --stopped --migrations-applied
```

In the workflow: tick `deploy`, `migrations_applied` and `stopped`.

**5. Copy the secrets from Railway.**

```sh
scripts/copy-secrets.sh           # shows names only, sends nothing
scripts/copy-secrets.sh --apply
```

Read the first output before running the second:

| Group | What to do |
|---|---|
| UNCLASSIFIED | Add the name to `config/env-names.json`. `--apply` refuses until you do |
| Set in wrangler.jsonc (differs) | Production will use our value. Edit `wrangler.jsonc` if Railway's is right |
| Decided by FLAG_PROFILE (differs) | `config/flags.json` wins over Railway |
| Over Cloudflare's 5 KB limit | Not copied. That feature stays off |
| Required but not in Railway | The API will not start without it |

**6. Start the API.** Background jobs run against production from this moment.

```sh
scripts/deploy.sh --migrations-applied
```

**7. Check it on its workers.dev address** (printed by step 6).

```sh
scripts/smoke.sh https://beam-api.<subdomain>.workers.dev
```

**8. APPROVAL 2: move the domain.** In the Cloudflare dashboard, open the Worker
`beam-api`, then Settings, Domains & Routes, and add `api.getbeam.fyi`. Remove
the old DNS record if asked. Then:

```sh
scripts/smoke.sh https://api.getbeam.fyi
```

The domain is not in `wrangler.jsonc`, so check it is still attached after the
next deploy. Once it is, set `workers_dev` to `false` and deploy again.

**9. Move the website.** Only now: it needs the API for the blog. Follow
[`apps/web/CLOUDFLARE.md`](../../../apps/web/CLOUDFLARE.md).

**10. Turn on all flags.** Read the next table first. Then set `FLAG_PROFILE` to
`all` in `wrangler.jsonc` and deploy.

## What `FLAG_PROFILE=all` does

`baseline` is what Railway ran. `all` adds the following. `config/flags.json`
lists every flag, and says why each one that stays off does so.

| Effect | Flags |
|---|---|
| Emails people | `DAILY_DIGEST` (owners with a verified pixel, daily 13:00 UTC), `OUTCOMES_DIGEST` (owners, Monday 15:00 UTC), `AGENT_CONCIERGE_CONVERSION` (an anonymous public call can trigger an email to the owner; daily cap) |
| Widens who a campaign may email | `CANDIDATE_OUTREACH`: people whose identity is not confirmed. You still approve each campaign |
| Writes to other systems on its own | `CRM_AUTO_PUSH` (new segments into customers' CRMs), `LEADPIPE_PIXEL_AUTOPROVISION` (creates pixels at the vendor, uses quota). `AD_AUDIENCES` writes only when a user pushes |
| Publishes on its own | `CHANGELOG_SYNC`: AI-written entries from merged pull requests, 30 seconds after start |
| Spends credits or quota | `ENRICH_CAPTURED_EMAIL_PDL`, `ENGAGE_OUTCOME_CAPTURE`, `SITE_ANALYSIS`, `CAMPAIGN_PLANNER_TOOLS`, `ENABLE_CONTENT_READER`, `ENABLE_GITHUB_READER` |
| Can mislabel real data | `SITE_INGEST_LIMIT` and `INGEST_VELOCITY` (untuned limits; flagged visitors drop out of metrics and outreach), `FINGERPRINT_V2_FALLBACK`, `OSINT_SITE_OVERLAP_PROMOTES`, `CADENCE_BOT_FLAG`, `WS2_CLASSIFIER` |
| Shows new screens to owners | `GTM_PLAN` (Strategy), `TEAM_SEATS`, `COMPANY_EXCLUSION`, `CTA_TYPES`, `ONSITE_GREETING`, `ACCOUNT_ROLLUP`, `SIGNAL_CREATIVE`, `AD_INSIGHTS`. `BROWSER_CAPTURE_REVIEW` also makes owners confirm each email a browser reports |
| Needs a key or data first | `INFLOW_X402`: without a key, paid routes answer 503. With a key, `INFLOW_ENVIRONMENT` is still `sandbox` and accepts test money. `IP_ORG_*`: the tables are empty until the first load |

To keep one flag off, change its value in `config/flags.json` to
`"off: <reason>"` and deploy.

## When something goes wrong

| Need | Do |
|---|---|
| Undo the flags | `FLAG_PROFILE` back to `baseline`, deploy |
| Undo a bad release | `npx wrangler rollback` for the Worker code. For the API, deploy the previous commit |
| Stop everything now | Set `SERVICE_STATE` to `stop` in the dashboard, or deploy with `--stopped`. Requests get 503 and no job runs |

Railway has nothing running, so pointing DNS back at it restores nothing. Do not
downgrade the database: the migrations only add things, so older code still works.

A restart takes a few seconds. Requests wait up to 25 seconds for it, then get 503
with `Retry-After`. The container restarts by itself within two minutes when a
setting or secret changes.

**During that restart, some requests wait 25 seconds for nothing.** The old
container gets up to 40 seconds to finish its open requests. Usually it needs a few
seconds, and waiting requests then succeed. If one long request holds it up, new
requests get their 503 only after 25 seconds. The Worker cannot tell the two cases
apart in advance, and an early 503 would lose requests that would have succeeded.

## What the Worker does by itself

| Problem | Reaction |
|---|---|
| The API hangs | Every minute the Worker calls `/health` and waits up to 10 seconds. After 3 failed checks in a row it restarts the container, about 3 to 4 minutes after the hang began. One slow answer changes nothing, and neither does a busy API that still answers requests. Log: `container_unresponsive_restarting` |
| The container crashes once | It starts again with the next request or cron tick, without a wait |
| It crashes again within 2 minutes of becoming healthy | Waits 10, then 20, then 40 seconds between starts. Requests get 503 at once meanwhile. A healthy run of 2 minutes resets this. Log: `container_crash_backoff` |

`/health` uses neither the database nor Redis, so an outage there never causes a
restart. Keep it that way.

## What a restart forgets

Redis lives inside the container and starts empty.

| Lost | Result |
|---|---|
| Hourly email cap | Rebuilt from the database, so it still holds |
| Daily spend caps (OSINT, site analysis, TinyFish, demo, readers) | Start again at zero: up to one extra day's cap per restart |
| "Already alerted" marks | An owner may get a repeat alert email |
| A social or CRM login in progress | The user tries again |
| Rate limits and caches | Rebuilt within minutes |

## Adding a setting

A unit test fails and prints the exact line to add.

- New on/off switch (`bool = False` in `apps/api/config.py`): one line in
  `config/flags.json`.
- Any other setting: one line in `config/env-names.json`, under `secrets` or
  `vars`. A setting in `vars` keeps its code default until you give it a value in
  `wrangler.jsonc`.

## Tests

```sh
npm run typecheck && npm test

# From the repository root. DATABASE_URL must be a throwaway local database.
docker build -t beam-api-local -f - . < infra/cloudflare/beam-api/Dockerfile
infra/cloudflare/beam-api/test/image-boot.sh beam-api-local baseline
```
