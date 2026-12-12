---
name: outbound-prospecting-innovate-decisions
description: INNOVATE Decision Summary for the outbound-prospecting program — 11 design choices with chosen/rejected/rationale, reconciled Workspace proposal, hidden requirement G-7, adjusted 7-phase list, PLAN strategy
feature: outbound-prospecting
phase: INNOVATE
date: 02-09-26
type: reference
status: decision-summary-locked, consumed by PLAN
---

# INNOVATE Decision Summary — Outbound Prospecting (02-09-26)

Produced by vc-innovate-agent (fable) from the locked SPEC + 4 research legs. Founder decisions (SPEC §Constraints) were NOT reopened.

**TL;DR:** Build Outbound as a *sibling* of inbound, not an extension: a thin owner-keyed `Workspace` (one per user, `Site.workspace_id` backfilled, `Site.user_id` and team seats untouched), a new per-workspace `prospects` + `prospect_provenance` store that never touches `visitors`/`identified_visitors`, a new `services/outbound/` send loop that reuses the bricks (Gmail OAuth client, suppression hashes, unsubscribe tokens, prompt fence, usage ledger) but never the site-keyed house (`campaign_sender`, `EmailSender`, `Campaign`, `Draft`). Hidden requirement: automatic reply/bounce hard-stops are impossible with today's send-only Gmail scope, so Phase 4b must add a minimal thread-metadata read scope (operator gate G-7). 7 phases with Phase 4 split into 4a/4b.

## Session-start facts (Tier 0)

- Related active plans: `engage-learning-agent` (Phase 3b owns `DraftStatus` + the only autonomy path), `icp-fit-semantic` (PVL cycle 3), general `pii-at-rest`, `capacity-hardening`.
- Worktree: uncommitted team-seats/RBAC feature (`team_member.py`, `routers/team.py`, `services/team.py`, `schemas/team.py`, `use-site-role.ts`, migration `a2d5f9c31e07` chained on `c5a91f3e07d4`).
- Already done on disk (drop from Phase 0, verify only): `apollo.py` uses `/api/v1/mixed_people/api_search`, has a `mock_external_apis` branch, rejects the `email_not_unlocked@` placeholder (commit `06d5345`); `_GUARDED_FILES` includes `hot_alert.py` + `outcome_digest.py` and the AST tripwire `test_every_is_emailable_identity_call_site_passes_all_three_args` requires exactly 3 args (commit `3b1534b`).
- `services/roster_ranking.py` does NOT exist on `main` (lives on `devjulley`/uncommitted per all-context). Phase 6 must not depend on it.

## Chosen approach: "Sibling, not extension"

Thin owner-keyed Workspace + isolated prospect store + a new outbound sender composing existing low-level helpers, leaving every site-keyed inbound path byte-identical. Only shape that satisfies AC-2 (invisible backfill), AC-8 (guard never widened), AC-9 (shared stores untouched), AC-12 (never SendGrid) and coexists with the uncommitted team-seats code without editing it.

## Decision table

| # | Choice | Chosen | Rejected | Why |
|---|---|---|---|---|
| 1 | Workspace shape | A. Thin owner-keyed Workspace: `workspaces.owner_user_id` UNIQUE at launch; `sites.workspace_id` nullable then backfilled; `Site.user_id` untouched; seats stay owner-keyed; `verify_site_access` unchanged; NEW `verify_workspace_access(db, ws_id, user, min_role)` resolves the owner and reuses `get_membership_role` | B. Workspace as real tenant (seats + plan move onto it): rewrites ~15 files filtering on `Site.user_id`, breaks in-flight RBAC, no launch benefit. C. Workspace only for outbound objects: violates decision 6 + AC-2. | Reuses the single existing access choke-point pattern; one new function is the whole tenancy surface. |
| 2 | Prospect store | C′. New `prospects` + `prospect_provenance` (+ outbound campaign tables) under Workspace; no phantom visitor ever minted | A. Phantom-visitor path (`contact_importer`): needs a Site, 5,000 cap, tags prospects `contact_import` (false provenance), routes through `_save_identified`/graph-adjacent code, AC-9 unprovable. B′. Hybrid mint-on-approval: still needs a Site or a hidden system Site (the rejected `tracking_enabled=False` shortcut in disguise). | The send loop must be new anyway (sequences, daily cap, no SendGrid fallback, per-contact halt); reusing `visitors` buys nothing and costs the wall. |
| 3 | Emailability gate | a. Separate `services/outbound/prospect_gate.py::is_sendable_prospect()`: pure, AST-purity-tested, reads verification result + lifecycle + jurisdiction + expiry + tombstone + role-address; provenance provider strings namespaced `outbound:*` and never written to `resolution_provider` | b. 4th param on `is_emailable_identity`: the shipped AST tripwire asserts exactly 3 args; editing it violates AC-8. c. New provider mapped to "person" by `identity_level()`: the exact one-line widening `test_outbound_identity_gate.py` exists to catch. | Prospects are not identities; own gate keeps `is_emailable_identity` frozen. Add a unit test that every `outbound:*` string returns False from `is_emailable_identity`. |
| 4 | Provider client layer | b. New `services/prospecting/` package mirroring the `services/ads/` registry+factory precedent: `base.py` (capability flags search/find/verify, `ProviderResult` carrying provenance), `hunter.py`, `millionverifier.py`, `pdl.py` (behind G-1), `apollo_oauth.py` (behind G-4), `mock.py`; reuse `identity_providers/base.py` `_http_retry`/`ProviderUnavailableError`/`safe_failure_detail`. Beam-owned keys via `settings`; no `user_api_keys` path for any outbound provider. Metering: `log_api_call(category="prospecting")` + additive nullable `api_usage_logs.workspace_id`; credits = `workspaces.outbound_credits_used` + lazy monthly reset (mirrors `monthly_identified_count`) + `PLAN_OUTBOUND_CREDITS` in `billing.py`; Beam-spend daily cap per workspace in Redis, fail-closed (mirrors `osint:paid`, not the fail-open hourly limiter) | a. Extend `identity_providers/*` mixins: bound to `IdentityResolver`/`Visitor`, return `IdentifiedVisitor`. Full ledger table à la identity-coop: heavier than needed. | Registry pattern proven in ads; counter + `api_usage_logs` is the smallest thing satisfying AC-18. |
| 5 | Apollo OAuth | a. New `outbound_provider_connections` table (workspace_id, provider, encrypted access/refresh, expires_at, scopes[], is_active), clone of `EmailSenderAccount` + `routers/email_sender_oauth.py` flow using `oauth_state` + `encryption.encrypt_token`; scopes = config constant locked at registration; Bearer auth; disconnect = `is_active=False` + token discard | b. `user_api_keys` vault: single string, no refresh/expiry, user-keyed, `ALLOWED_PROVIDERS` invites a paste box. | Keeps data-provider tokens separate from mailbox tokens. AC-5 live leg Agent-Probe until G-4; mock synthesizes token; unit test greps `services/prospecting/` for `apollo_api_key` (must be absent). |
| 6 | Sending path | c. New `services/outbound/sender.py` calling `send_via_gmail` / new `send_via_microsoft` directly, no fallback; per-mailbox daily cap `outbound_daily:{sender_id}:{day}` in Redis fail-closed + DB count of today's touchpoints as second check; RFC 8058 (`List-Unsubscribe-Post` + POST handler on existing `/unsubscribe`); postal footer from `workspaces.postal_address`; `EmailSender.send` gains additive `purpose` kwarg that raises on `"outbound"` AND an import tripwire (`services/outbound/*` never imports `email_sender`). Mailboxes: extend `email_senders` additively (`provider="microsoft"`, `daily_cap`, `paused_at`, `complaint_count`), new `email_providers/microsoft.py` mirroring `gmail.py` | a. `EmailSender.send` (SendGrid): forbidden. b. `campaign_sender.send_campaign_emails`: site-keyed, hourly cap, SendGrid fallback, no sequences. | The 50/hour/site limiter is simply not consulted (no site); the daily cap is the outbound limiter. |
| 7 | Approval + campaign model | b. New outbound objects: `outbound_campaigns` (icp_filter JSONB + `filter_approved_at/by`, `list_approved_at/by/list_hash`), `outbound_sequence_steps` (order, delay_days, subject/body templates, `template_hash`, `template_approved_at/by`), `outbound_campaign_contacts` (prospect_id, state, halted_reason, next_step_at), `outbound_touchpoints` (UNIQUE campaign/prospect/step = double-send guard), `outbound_approval_audit` (append-only). Re-approval = stored hash ≠ current hash. Template generation via new `agents/outbound_planner.py` reusing `campaign_planner`'s JSON shape + `prompt_safety`; AC-15 token whitelist derived from the approved template. Zero relation to `Draft`/`DraftStatus`/`autonomy_gate`. | a. Reuse `Campaign`/`CampaignTouchpoint` with nullable `site_id`: every reader assumes site; single `approved_at` cannot express three-part approval. Reusing `Draft`: collides with 3b's enum ownership. | Outbound calls nothing in `engage_*`; 3b's "never auto-send" stays true because outbound sends only approved templates. |
| 8 | Jurisdiction | Provider country field, normalized ISO-2, stored on the prospect; missing/ambiguous = non-US = excluded (fail-closed); TLD `.de`/`.vn` is a second refuse signal even if provider says US; no geoip (no IP). Constants `ALLOWED_COUNTRIES={"US"}`, `HARD_BLOCKED={"DE","VN"}`, `EU_EEA_OFF` live in the pure gate module which imports no `settings` (AST-asserted), so no override can exist. Enforced at list-build (reason shown), at approval (list hash covers allowed rows only), at send (gate re-run per send) | TLD as primary: wrong for `.com` multinationals. Geoip: nothing to geolocate. | Three enforcement points satisfy AC-11 "even with every flag on". |
| 9 | Provenance / TTL / tombstone | `prospect_provenance` rows (provider, retrieved_at, fields[], confidence, expires_at) one per fetch; `prospects.expires_at = min(provenance)`, per-provider TTL constant; expiry hidden at read time + nightly delete sweep; source line = pure `render_source_line()` inserted as a fixed block into step 1 (not AI text, AC-15 safe); UI card on prospect detail. Tombstone = existing `SuppressionEntry(scope="erased")` via `email_hash`; prospect mint checks the same `SUPPRESSED_SCOPES` tuple `contact_importer` uses; erasure = synchronous per-workspace delete + tombstone (no cross-tenant sweep because prospects never enter the graph) | New tombstone table: duplicates `suppression_list`. `enqueue_erasure`: visitor-keyed, graph-targeted. | AC-17's cross-tenant hash-only never-again list is also `suppression_list`; PLAN must confirm no list endpoint enumerates the new/erased scope. |
| 10 | Billing | a. Second Gumroad product (add-on permalink); webhook maps (owner user → workspace) writing `workspaces.outbound_plan/outbound_period_end`; `billing.py` gains `PLAN_OUTBOUND_CREDITS` + `get_effective_outbound_plan`; `plans.ts` gains `OUTBOUND_PLANS`; operator placeholder prices until G-6; `monthly_identified_count`, `PLAN_LIMITS`, `daily_resolution_budget` untouched | b. Fold credits into Max: violates decision 1. c. Stripe: legacy. | Limits attach to Workspace by column placement, not by moving the plan off User. |
| 11 | Phase split | 7 phases kept; Phase 4 split into 4a/4b (engage 3a/3b precedent); Phase 0 shrinks (two items already done) | Merge 0 into 1: 0's mock/marker fixes gate every later automated AC and touch shared files best landed alone. | |

## Reconciled Workspace proposal (G-5) with backfill

```
workspaces
  id UUID PK
  owner_user_id UUID FK users.id  -- UNIQUE at launch (the ONLY thing encoding "one per owner")
  name, postal_address (nullable), outbound_plan, outbound_period_end,
  outbound_credits_used, outbound_cycle_reset_at, created_at, updated_at
sites
  + workspace_id UUID FK workspaces.id NULLABLE, indexed   (user_id UNCHANGED)
```

Backfill (one migration, additive + reversible):
1. `CREATE TABLE workspaces`; `ALTER sites ADD workspace_id NULL`.
2. `INSERT INTO workspaces (owner_user_id, name) SELECT id, coalesce(full_name,email) FROM users` (every user, not only site owners, AC-2).
3. `UPDATE sites SET workspace_id = w.id FROM workspaces w WHERE w.owner_user_id = sites.user_id`.
4. Downgrade: drop column, drop table.
5. App: `get_or_create_default_workspace(user)` called from `create_site` and the outbound routers (referral-code lazy-mint precedent). NOT NULL on `sites.workspace_id` deferred to a later migration once an integration test asserts zero NULLs.

Coexistence with the uncommitted team-seats code:
- Phase 1 edits none of the five team files. `team_member.py:4` / `team.py:4` docstrings ("no workspace entity") become stale; record a backlog note to amend after that feature commits. `verify_site_access(min_role=)` called as-is.
- `verify_workspace_access` = lookup workspace → if `owner_user_id == user.id` return → if `min_role=="owner"` 404 → else `get_membership_role(db, owner_user_id, user.id)` + `ROLE_ORDER` compare → 404 never 403. AC-3's role matrix reuses seat rows unchanged.
- Forward-compat (G-5): moving seats/plan onto Workspace later = (i) drop UNIQUE on `owner_user_id`, (ii) add `workspace_members(workspace_id, user_id, role)` backfilled from `team_members`, (iii) rewrite `get_membership_role` to consult it, (iv) optionally move plan columns. Every outbound table keys on `workspace_id` (never `user_id`) and the tenancy check is one function, so no outbound data moves. `Site.user_id` stays as a denormalized owner cache.

## Hidden requirement the SPEC assumed away (G-7)

Connect-Gmail requests `gmail.send` only; Microsoft `Mail.Send` is the same shape. With send-only scopes Beam cannot observe replies or hard bounces (mailer-daemon DSNs land in the customer's mailbox). AC-14's automatic reply/bounce halts therefore force a minimal read scope on the OUTBOUND mailbox consent (Gmail `gmail.metadata`, a restricted scope needing Google OAuth verification; Graph `Mail.ReadBasic`), polling only thread ids Beam itself created, storing no bodies. Options: (A) read-scope polling [chosen]; (B) manual "mark replied" only (violates AC-14, bounces invisible); (C) Reply-To alias on Beam (contradicts "replies live in the customer's inbox"). Consequence: new operator gate G-7 Google restricted-scope verification for the outbound consent screen; AC-14 reply/bounce legs Fully-Automated in mock (thread fixture) and Agent-Probe live. The inbound Connect-Gmail consent is NOT widened. Until G-7 is granted: manual halt + verified-only is the shipped behavior (4a).

## Key constraints accepted

- `is_emailable_identity` signature, semantics and both tripwires frozen; prospects use their own gate and `outbound:*` provider strings.
- No outbound code imports `email_sender`, `campaign_sender`, `engage_*`, or reads `settings.apollo_api_key`; each enforced by an AST/import tripwire.
- All outbound tables key on `workspace_id`; none carry `site_id`; `Site.user_id` and `team_members` are read-only to this program.
- Every gate runs flag-ON against real Postgres/Redis (flag-OFF-only evidence is vacuous); `DATABASE_URL` pinned to localhost in every command.
- Hard-stop automation requires the read-scope consent (G-7).
- Phase 1 edits none of the five uncommitted team-seats files.

## Risk predictions (vc-predict, verdict CAUTION)

| Topic | Resolution |
|---|---|
| One-per-owner Workspace | Keep A; ship a route-sweep 404 test in Phase 1 (foreign-id 404 must hold on every outbound route). |
| Read scope for hard stops | Accept; G-7 gate; 4a works without it; poll metadata only, per campaign with backoff; separate consent screen explains "only threads we sent". |
| Fail-closed daily cap | Accept; DB touchpoint count as tiebreak; UI shows "paused: rate guard". |
| Placeholder/pattern-guessed emails | Hunter `domain-search` returns pattern-inferred addresses; never "verified" without a verifier pass; gate reads the stored verification row only. |
| Migration on prod | Railway auto-applies on push; Phase 1 = high-risk class → manual evidence pack; DSN pinned to localhost in every gate. |
| `suppression_list` as tombstone + cross-tenant list | Confirm `/privacy` list endpoint is admin-only or filtered so the new/erased scope is non-enumerable (PLAN item). |

Risk summary carried to PLAN: (1) Google restricted-scope verification timeline, Medium/Medium; (2) uncommitted team-seats feature landing mid-Phase-1, Medium/Medium, mitigated by "Phase 1 touches none of those files" + Phase 0 exit gate; (3) provider country fields sparse → many exclusions → weak lists, Medium/Low, mitigated by fail-closed + visible reasons; (4) `-m unit` marker blindness still hiding guard tests, verify in Phase 0; (5) `roster_ranking.py` absent on `main`, Phase 6 entry gate must import it or Phase 6 ships its own ranker.

STRIDE quick scan: Spoofing — OAuth `state` reuse via existing `oauth_state`; Tampering — approval hashes + append-only audit; Repudiation — audit rows carry user id; Info disclosure — never log prospect email/bodies, hash-only suppression; DoS — fail-closed spend cap + provider backoff; Elevation — viewer cannot approve (`min_role="member"`), only owner connects mailbox/billing (`min_role="owner"`).

Edge cases (vc-scenario, top rows): DE-domiciled person with US provider country → TLD refuse wins; prospect erased mid-sequence → tombstone checked at send → halted; mailbox disconnected mid-campaign → campaign auto-pauses, never falls back; two owners' workspaces search the same person → separate rows, separate provenance, one shared tombstone; credit exhaustion after approval → sends continue (free), paid steps stop.

## Adjusted phase list (entry gates + parallel safety)

| Phase | Scope (delta from SPEC) | Entry gate | Parallel-safe with |
|---|---|---|---|
| 0 Prerequisites | Mock branch on `EmailSender.send` + `gmail.send_message`; Hunter mock; fix `-m unit` deselecting guard tests; DROP "apollo endpoint" and "tripwire extension" (done, verify only); send G-1/G-2 requests. Exit gate: team-seats feature committed OR Phase 1 blast radius formally excludes its five files. | none | — |
| 1 Workspace + prospect store + gate | As SPEC + `verify_workspace_access`, `get_or_create_default_workspace`, `api_usage_logs.workspace_id`, route-sweep 404 test, docstring-drift backlog note. High-risk class (schema + auth) → manual evidence pack. | Phase 0 | — |
| 2 Providers + metering | `services/prospecting/` registry, Hunter/MillionVerifier/PDL(G-1)/Apollo-OAuth(G-4) + `outbound_provider_connections`, verification gate, provenance rows, credits counter + fail-closed spend cap, queued search/verify jobs. | Phase 1 | — |
| 3 ICP + search UI | As SPEC; consumes icp-fit v2 when its flag is on, degrades otherwise. | Phase 2 | 4a |
| 4a Outreach core | Outbound campaign/sequence/contact/touchpoint/audit tables, three-part approval with hashes, template planner + token whitelist, source line, RFC 8058 + POST unsubscribe + postal footer, send-time suppression (both scopes) + role-address rules, jurisdiction-at-send, Gmail-only sender with daily cap, manual halt, `EmailSender` outbound refusal + import tripwire. | Phase 2 | 3 |
| 4b Mailbox providers + signals | M365 OAuth + `microsoft.py`, outbound read-scope consent + thread polling (reply/bounce halts), complaint monitor auto-pause, SPF/DKIM/DMARC pre-check. | 4a; G-7 for the live leg | 5 |
| 5 Billing + SKU + copy | As SPEC; second Gumroad product; workspace-scoped limits; sub-processor list; G-2 posture. | 3 + 4a | 4b |
| 6 Warm outbound | As SPEC; ranker = `roster_ranking.py` only if present on the branch at entry (not on `main` today), else a small in-phase ranker. | 4b + 5; both SKUs | — |

Stopping points: usable dark after 4a/4b, sellable after 5.

## Strategy recommendation for PLAN (as evaluated by INNOVATE)

Score 7/7. Recommended: agent team, 6 opus planners × 2 rounds (M1 umbrella + blast-radius registry + charter; M2 Phases 0+1; M3 Phase 2; M4 Phases 3+6; M5 Phases 4a+4b; M6 Phase 5). Rationale: eight phase plans share files (`config.py`, `billing.py`, `email_senders` model, suppression scopes, `api-types.ts`, `plans.ts`) and must keep blast radii disjoint. Orchestrator adaptation (no TeamCreate/SendMessage available in this environment): umbrella + registry + stubs first by one opus planner, then 6 parallel opus phase planners bound by the registry, then one fable consistency reviewer.

Optional deep work for PLAN: `vc-scenario --deep` on Phase 4a send loop; `vc-security` on OAuth consent + token storage; `vc-docs-seeker` for Gmail `users.threads.get` (metadata format), Microsoft Graph `sendMail`/`Mail.ReadBasic`, Hunter `email-verifier`, MillionVerifier v1, PDL Person Search, Apollo OAuth partner endpoints — none confirmed from source, PLAN must not hardcode signatures.

Known-gaps carried into PLAN: live Apollo partner handshake (G-4), Google restricted-scope verification (G-7), real Gmail/M365 send + thread-metadata smoke (needs-live-provider, founder double opt-in), PDL §2.2 written confirmation (G-1).

PHASE_COMPLETE: INNOVATE — Decision Summary written. Status: DONE_WITH_CONCERNS.
