---
name: plan:outbound-prospecting-phase-01-workspace-prospect-store
description: "Outbound Prospecting — Phase 1: thin owner-keyed Workspace with invisible backfill, isolated per-workspace prospect store, and the separate outbound sendability gate"
date: 05-09-26
feature: outbound-prospecting
metadata:
  node_type: memory
  type: plan
  feature: outbound-prospecting
  phase: 1
---

# Phase 1 — Workspace + Prospect Store + Outbound Gate

**Program:** outbound-prospecting
**Umbrella plan:** `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/outbound-prospecting-umbrella_PLAN_05-09-26.md`
**Date**: 05-09-26
**Status**: ⏳ PLANNED
**Complexity**: COMPLEX (phase of a phase program)
**Phase status:** ⏳ PLANNED
**Report destination:** `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-01-workspace-prospect-store_REPORT_05-09-26.md` (flat in the program task folder)
**Execute anchor:** this file is the primary execute anchor for this phase; supporting phase files (context only, never execute targets) are the umbrella plan and `phase-blast-radius-registry.md`.

---

## Session Goal

Build the tenancy home and the data wall: a thin owner-keyed `Workspace` above `Site`, an isolated
per-workspace prospect store, and a **separate** outbound sendability gate — so that
`is_emailable_identity` never has to be widened and no prospect ever touches a shared store.

**Observable outcome:** after the migration, every existing user owns exactly one workspace
containing all of their sites, the full existing integration lane is unchanged, a foreign workspace
id returns 404 on every outbound route, and a complete prospect create → expire → erase lifecycle
leaves `beam_identity_graph`, `visitors`, `identified_visitors` and the co-op tables with
byte-identical row counts.

---

## Overview

Phase 1 adds a **thin owner-keyed `Workspace`** (`owner_user_id` UNIQUE at launch), backfills one
workspace per existing user and re-parents every site, and creates a **per-workspace `prospects` +
`prospect_provenance` store that never touches `visitors`, `identified_visitors`,
`beam_identity_graph`, or the identity co-op**. It also adds the **separate outbound sendability
gate** (`apps/api/services/outbound/prospect_gate.py`).

This is the load-bearing phase: every later phase keys on `workspace_id`. It is a **high-risk class**
phase (schema/data migration **and** auth/tenancy) and requires a manual evidence pack before EXECUTE.

Two reuse anchors confirmed against source on 05-09-26, both **read-only** to this phase:

- `ROLE_ORDER` is defined at `apps/api/models/team_member.py:42` = `{"viewer": 0, "member": 1,
  "owner": 2}` and imported by `apps/api/dependencies.py:17`.
- `get_membership_role(db, owner_user_id, member_user_id)` lives at
  `apps/api/services/team.py:49`. `verify_site_access` (`apps/api/dependencies.py:32-63`) is the
  exact shape `verify_workspace_access` mirrors: owner short-circuit → `min_role == "owner"` means
  refuse without a query → otherwise membership lookup → `ROLE_ORDER` compare → **404 on every
  denial, never 403**.

Context: `process/context/all-context.md` (migration-head status, the `.env`-points-to-prod hazard,
Business Guardrails), `process/context/tests/all-tests.md` (integration lane, disposable-PG recipe,
the `create_all`-never-runs-alembic trap, the shared `retarget_agent_test` DB race).

---

## Entry Gate

- Phase 0 exit gate green, **including** the team-seats coexistence condition: either the
  uncommitted team-seats/RBAC feature is committed, or this phase's blast radius formally excludes
  its five files. *Status at PLAN time: the exclusion branch already holds — see §Team-Seats
  Coexistence below.*
- Current alembic head re-derived **live**, never trusted from a written-down hash:
  ```bash
  DATABASE_URL=postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent \
    .venv/bin/python -m alembic -c apps/api/alembic.ini heads
  ```
  The new migration chains onto whatever that returns at EXECUTE time. *Observed on disk at PLAN
  time: `a2d5f9c31e07` (add_team_members) is the newest file, chained on `c5a91f3e07d4`. Treat that
  as informational only — concurrent programs move the head, and `a2d5f9c31e07` itself is part of
  the uncommitted team-seats work.*

**Depends-on:** Phase 0

---

## SPEC Acceptance Criteria This Phase Proves

| AC | Contribution | proven by / strategy |
|---|---|---|
| AC-1 | Outbound-only workspace with zero sites renders; no site id or site selector required. Backend leg only — the browser leg is Phase 3's UI. | `outbound_workspace_zero_sites_routes` · `Fully-Automated` (backend); browser leg deferred, see §Known-Gap |
| AC-2 | Invisible backfill: every user owns exactly one default workspace; existing lane unchanged; migration applies and reverts cleanly from an EMPTY DB. | `workspace_backfill_one_default_per_user_all_sites_reparented` · `Fully-Automated`; `migration_round_trip_empty_db` · `Hybrid` |
| AC-3 | Workspace tenancy = site tenancy: foreign workspace id ⇒ 404 not 403; viewer/member/owner min-role rule reused from team seats. | `workspace_foreign_id_404_never_403` + `workspace_team_role_min_role_matrix` · `Fully-Automated` |
| AC-8 | `is_emailable_identity` frozen; prospects use their own gate; `outbound:*` provider strings return False from the shipped guard. | `outbound_provider_strings_never_emailable` + `prospect_gate_is_separate_from_identity_gate` · `Fully-Automated` |
| AC-9 | Prospect data never crosses the wall — shared-store row counts unchanged after a full prospect lifecycle. | `prospect_flow_leaves_shared_stores_untouched` + `cross_workspace_prospect_isolation` · `Fully-Automated` |
| AC-10 (partial) | Storage-side expiry + tombstone: `expires_at` on prospects; mint-time tombstone check. The send-side half is Phase 4a. | `prospect_ttl_expiry_blocks_gate` + `erasure_tombstone_blocks_remint` · `Fully-Automated` |
| AC-11 (partial) | Jurisdiction constants live in a settings-free pure module, so no override can exist. The send-time re-check is Phase 4a. | `jurisdiction_gate_matrix_us_allow_de_vn_refuse_eu_off` + `prospect_gate_imports_no_settings` (AST) · `Fully-Automated` |
| AC-19 (partial) | Flag-off leaves zero outbound surface. | `outbound_flag_off_all_routes_404` · `Fully-Automated` |

---

## Scope

**In scope**
- `workspaces` table + `sites.workspace_id` (nullable, indexed, backfilled). `Site.user_id` untouched.
- One additive, reversible migration: create table → insert one workspace per **user** → update
  sites by owner match → downgrade drops column then table.
- `get_or_create_default_workspace(user)` (lazy mint) called from `create_site`
  (`apps/api/routers/sites.py:101`) and from the outbound routers.
- `verify_workspace_access(db, workspace_id, user, min_role)` — resolve owner, reuse
  `get_membership_role` + `ROLE_ORDER`, 404 never 403.
- `prospects` + `prospect_provenance` tables (workspace-keyed, lifecycle state, ISO-2 country,
  expiry, verification reference, PII ciphertext + blind index).
- `apps/api/services/outbound/prospect_gate.py::is_sendable_prospect()` — pure, imports no
  `settings` (AST-asserted), constants `ALLOWED_COUNTRIES = {"US"}`, `HARD_BLOCKED = {"DE", "VN"}`,
  `EU_EEA_OFF`.
- `api_usage_logs.workspace_id` (additive, nullable).
- Route-sweep 404 test over every registered outbound route.
- Master `outbound_prospecting_enabled` flag, default OFF — **one line** in `config.py`.
- Backlog note stub for the stale team-seats docstrings.

**Out of scope**
- Any provider call, credit meter, campaign, or send path (Phases 2–6).
- `NOT NULL` on `sites.workspace_id` — deferred to a later migration once an integration test
  asserts zero NULLs in steady state.
- Editing any of the five team-seats files.
- Moving seats or plan entitlement onto the workspace (G-5 forward-compat note only).
- The full `## ─── Outbound prospecting ───` settings block — Phase 2 is its sole owner.
- Any prospect *acquisition* logic — Phase 1 stores and gates; Phase 2 fetches.

---

## Blast Radius

Exactly the registry's `## Phase 1` claim. **20 files** (13 new, 4 narrow modifications, plus tests).

**Create**

| File | Contents |
|---|---|
| `apps/api/models/workspace.py` | `Workspace` |
| `apps/api/models/prospect.py` | `Prospect`, `ProspectProvenance` |
| `apps/api/migrations/versions/<rev>_add_workspaces_and_prospects.py` | the single Phase 1 migration |
| `apps/api/services/workspace_access.py` | `verify_workspace_access`, `get_or_create_default_workspace` |
| `apps/api/services/outbound/__init__.py` | package marker (empty; must import nothing) |
| `apps/api/services/outbound/prospect_gate.py` | `is_sendable_prospect` + jurisdiction constants |
| `apps/api/schemas/workspace.py` | `WorkspaceOut`, `WorkspaceCreate` |
| `apps/api/routers/workspaces.py` | flag-gated workspace routes |
| `tests/unit/test_prospect_gate.py` | gate matrix + AST purity |
| `tests/unit/test_outbound_identity_gate.py` | **APPEND ONLY — the file already exists** (see below) |
| `tests/integration/test_workspace_tenancy.py` | 404 sweep + role matrix |
| `tests/integration/test_workspace_backfill.py` | backfill arithmetic + wall integrity |

**Modify (narrow)**

| File | Exact edit | Forbidden |
|---|---|---|
| `apps/api/models/site.py` | add `workspace_id` column + relationship | touching `user_id` (:16) or any other column |
| `apps/api/models/api_usage.py` | add nullable `workspace_id` | touching `site_id`, `category`, or the three existing indexes |
| `apps/api/config.py` | **one line**: `outbound_prospecting_enabled: bool = False` | creating the settings block (Phase 2 owns it) |
| `apps/api/main.py` | append one flag-gated router mount | reordering any existing mount |
| `apps/api/routers/sites.py` | call `get_or_create_default_workspace` on the true-create path | any other change to `create_site` |

**Risk class: HIGH — schema/data migration + auth/tenancy.** A manual evidence pack is required
before EXECUTE (`vc-risk-evidence-pack`) — see §High-Risk Evidence Pack.

---

## Potential Blast Radius Conflicts

**ALL RESOLVED 05-09-26** by the outer-PLAN consistency review; the registry now matches this
section. See the umbrella's `## Pre-PVL Conflict Resolution` (C1, C2, C3, C4) and
`## Pre-PVL Arbitration Log (05-09-26)` (A1, A2, A3, A4). Items 1-3 below are the original flags,
kept for provenance; item 4 is the granted supplement request from Phase 3.

Two registry corrections and one addition. **Nothing another phase owns is taken.**

1. **`apps/api/models/api_usage_log.py` does not exist.** The model is
   `apps/api/models/api_usage.py`, class `ApiUsageLog` (`__tablename__ = "api_usage_logs"`,
   verified 05-09-26). Same file, different name — a registry typo, **not** a conflict. Phase 1
   edits `api_usage.py`. Flagged for the consistency reviewer; the registry is not edited by this
   planner.
2. **`tests/unit/test_outbound_identity_gate.py` already exists on disk** (6,249 bytes, no
   `pytestmark` — hence Phase 0's marker fix). The registry lists it under Phase 1 CREATE. Phase 1
   therefore **appends** the `outbound:*` cases to the existing file rather than creating it, and
   **never edits or deletes an existing assertion in it** (AC-8 forbids editing the shipped gate
   test to pass). Flagged for the consistency reviewer.
3. **`apps/api/routers/sites.py` is not in any phase's registry claim.** Phase 1 needs a
   `get_or_create_default_workspace(user)` call inside `create_site` (INNOVATE decision 1's
   reconciled proposal, step 5). No other phase claims this file anywhere in the registry, so
   there is no owner to conflict with — but it is an addition beyond the literal Phase 1 list.
   **Surfaced, not silently taken.** If the reviewer or PVL prefers, the alternative is a
   lazy mint on first outbound-route access only, at the cost of leaving new post-migration sites
   with a NULL `workspace_id` until the owner opens an outbound screen.
   **RESOLVED 05-09-26:** granted. `apps/api/routers/sites.py` is now a Phase 1 registry claim,
   scope-fenced to that one call inside `create_site`. The lazy-mint alternative is not taken.
4. **`workspaces.icp_definition JSONB NULL` — supplement request GRANTED (05-09-26).** Phase 3
   (Conflict 1) has no migration of its own and does not own `models/workspace.py`, so its saved-ICP
   surface needs one nullable column here. Added to the registry's Phase 1 migration claim and to
   Step A1b above, marked **time-sensitive: before Phase 1 EXECUTE**. Phase 1 neither reads nor
   writes the column; it is storage carried for a downstream phase.

---

## Team-Seats Coexistence

Phase 1 edits **none** of the five files. The reuse is import-only:

```
apps/api/services/workspace_access.py
  from apps.api.models.team_member import ROLE_ORDER      # models/team_member.py:42
  from apps.api.services.team import get_membership_role  # services/team.py:49
```

Consequences recorded, not acted on:

- `apps/api/models/team_member.py:4` and `apps/api/services/team.py:4` docstrings assert "There is
  deliberately NO workspace entity". After this phase those sentences are stale. **Do not edit
  them** — they belong to uncommitted work owned by another session. Write the backlog stub
  (Step E3) to amend them after that feature commits.
- If `verify_workspace_access` turns out to *require* editing one of the five files, that is a
  BLOCKED condition — surface it, do not edit. Based on the source read (both symbols are plain
  module-level exports), no edit should be needed.

---

## Implementation Checklist

### Step A — Workspace model + migration

- [ ] **A1.** Create `apps/api/models/workspace.py` with class `Workspace`
      (`__tablename__ = "workspaces"`): `id` UUID PK default `uuid4`; `owner_user_id` UUID FK
      `users.id` `ondelete="CASCADE"`, **`unique=True`** (the only thing encoding one-per-owner);
      `name` String(200) not-null; `postal_address` Text nullable; `outbound_plan` String(20)
      not-null `server_default="free"`; `outbound_period_end` DateTime(tz) nullable;
      `outbound_credits_used` Integer not-null `server_default="0"`; `outbound_cycle_reset_at`
      DateTime(tz) nullable; `created_at` / `updated_at` DateTime(tz) `server_default=func.now()`.
      Match the `team_member.py` / `api_usage.py` column style exactly.
- [ ] **A1b.** In the same `Workspace` class, add `icp_definition: Mapped[dict | None] =
      mapped_column(JSONB, nullable=True)` — the whole ICP filter object, schema-versioned by an
      inner `"v": 1` key, exactly like `sites.site_profile`. **Requested by Phase 3 (Conflict 1),
      granted at the 05-09-26 outer-PLAN arbitration (log item A4 / resolution C4) — and it is
      TIME-SENSITIVE: it must be in this migration BEFORE Phase 1 EXECUTE.** Phase 3 ships no
      migration of its own and does not own this model; if this column is missing when Phase 3
      starts, Phase 3 loses saved-ICP persistence and falls back to a request-scoped filter.
      Phase 1 writes and reads nothing from this column — it is storage for a downstream phase.
- [ ] **A2.** In `apps/api/models/site.py`, add **only**:
      `workspace_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True),
      ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True, index=True)`.
      `Site.user_id` (:16) is untouched — it stays the denormalized owner cache every existing
      owner-scoped sweep reads.
- [ ] **A3.** In `apps/api/models/api_usage.py`, add **only** a nullable
      `workspace_id: Mapped[uuid.UUID | None]` with `index=True`. Do not alter the three existing
      `__table_args__` indexes.
- [ ] **A4.** Re-derive the live head (see §Entry Gate) and write
      `apps/api/migrations/versions/<rev>_add_workspaces_and_prospects.py` with
      `down_revision = "<the head observed at EXECUTE time>"`. Follow the `a2d5f9c31e07` style: a
      prose docstring stating what is additive/reversible and what it chains onto, then
      `upgrade()` / `downgrade()`.
      `upgrade()` in this exact order:
      1. `op.create_table("workspaces", ...)` with a unique constraint on `owner_user_id`.
      2. `op.add_column("sites", sa.Column("workspace_id", ..., nullable=True))` + index.
      3. `op.execute("INSERT INTO workspaces (id, owner_user_id, name, created_at, updated_at)
         SELECT gen_random_uuid(), id, coalesce(nullif(full_name,''), email), now(), now()
         FROM users")` — **every user, not only site owners** (AC-2 requires an outbound-only
         customer to have a workspace even with zero sites). `User.full_name` is nullable
         (`models/user.py:18`), `email` is not-null (:16), so `coalesce` cannot produce NULL.
      4. `op.execute("UPDATE sites SET workspace_id = w.id FROM workspaces w
         WHERE w.owner_user_id = sites.user_id")`.
      5. `op.add_column("api_usage_logs", sa.Column("workspace_id", ..., nullable=True))` + index.
      6. `op.create_table("prospects", ...)`, `op.create_table("prospect_provenance", ...)`
         (Step C).
      `downgrade()` reverses in exact inverse order, ending with `op.drop_table("workspaces")`.
      *UNVERIFIED — whether `gen_random_uuid()` is available (pgcrypto vs. PG13+ built-in) is not
      confirmable from repo source; confirm in phase RESEARCH against the actual server version, or
      generate ids in Python and insert row-by-row. Do not assume.*
- [ ] **A5.** Live round-trip on a **disposable** Postgres from an EMPTY DB: up → down → up.
      Never the dev DSN, never `.env`. See the Exit Gate command block.
      **Gate:** the round-trip block exits clean in both directions with a single head.

### Step B — Access + lazy mint

- [ ] **B1.** Create `apps/api/services/workspace_access.py`.
      `get_or_create_default_workspace(db, user) -> Workspace`: select by `owner_user_id`; if
      absent, insert with `name = user.full_name or user.email`; on `IntegrityError` from the
      unique constraint (concurrent mint), roll back to a savepoint and re-select. Never two
      workspaces for one owner.
- [ ] **B2.** In the same module, `verify_workspace_access(db, workspace_id, user, min_role="member")
      -> Workspace`, mirroring `dependencies.py:32-63` line for line:
      1. select the workspace; if absent → `HTTPException(404, "Workspace not found")`;
      2. `if ws.owner_user_id == user.id: return ws`;
      3. `if min_role == "owner": raise HTTPException(404, ...)` — skip the query, exactly as
         `verify_site_access` does at :58-60;
      4. `role = await get_membership_role(db, ws.owner_user_id, user.id)`;
      5. `if role is None or ROLE_ORDER[role] < ROLE_ORDER[min_role]: raise HTTPException(404, ...)`;
      6. return.
      **Every** denial path is 404 with the identical detail string — a different message or a 403
      anywhere leaks workspace existence and fails AC-3.
- [ ] **B3.** Create `apps/api/schemas/workspace.py` and `apps/api/routers/workspaces.py`. Every
      route depends on `get_current_user` and routes its workspace id through
      `verify_workspace_access`. Read endpoints use `min_role="viewer"`; writes default to
      `"member"`; billing/postal-address edits use `"owner"` — the same opt-down/opt-up policy
      `verify_site_access`'s docstring describes.
- [ ] **B4.** Mount in `apps/api/main.py` as an **append**, gated on
      `settings.outbound_prospecting_enabled` so flag-off means the routes are never registered
      (404 by absence, which is stronger than a 404 branch).
- [ ] **B5.** In `apps/api/routers/sites.py::create_site`, call
      `await get_or_create_default_workspace(db, user)` on the **true-create path only** — after
      the 409 and dedup-200 short-circuits (:121-129) and after the plan-limit check (:131-166),
      immediately before the Site row is constructed — and set `workspace_id` on the new Site. The
      dedup and 409 branches must stay byte-identical. See §Potential Blast Radius Conflicts item 3.
- [ ] **B6.** Route-sweep test: enumerate every route on the outbound router at runtime (via the
      app's route table, not a hardcoded list, so later phases' routes are covered automatically)
      and assert each returns 404 for a workspace id owned by a different user.
      **Gate:** `DATABASE_URL=…localhost:5433… .venv/bin/python -m pytest
      tests/integration/test_workspace_tenancy.py -q` → 0 failed.

### Step C — Prospect store

- [ ] **C1.** Create `apps/api/models/prospect.py`. `Prospect` (`__tablename__ = "prospects"`):
      `id` UUID PK; `workspace_id` UUID FK `workspaces.id` `ondelete="CASCADE"` **not-null,
      indexed** — and **no `site_id` column, ever** (hard safety constraint);
      `email_ciphertext` Text nullable + `email_bidx` String(64) nullable indexed (the exact
      pattern at `models/visitor_email.py:67-68` — never a plaintext address column);
      `full_name`, `title`, `company_domain`; `country` String(2) nullable (ISO-2, NULL means
      unknown means excluded — fail closed); `lifecycle_state` String(20) not-null with a
      `CheckConstraint` over the SPEC's per-contact states (`found`, `verified`, `unsendable`,
      `excluded`, `refused`, `halted`, `expired`); `verification_result` String(20) nullable;
      `expires_at` DateTime(tz) nullable; timestamps. Unique on
      `(workspace_id, email_bidx)` so the same person in two workspaces is two independent rows
      (INNOVATE edge case: separate rows, separate provenance, one shared tombstone).
- [ ] **C2.** `ProspectProvenance` (`prospect_provenance`): `prospect_id` FK cascade; `provider`
      String(50) — values namespaced `outbound:*` and **never** written to
      `IdentifiedVisitor.resolution_provider`; `retrieved_at`; `fields` JSONB; `confidence` Float;
      `expires_at`. One row per fetch. `Prospect.expires_at` is maintained as the **min** of its
      provenance rows' `expires_at`.
- [ ] **C3.** Mint-time tombstone check: before inserting a `Prospect`, call
      `is_email_suppressed_any(db, email, SUPPRESSED_SCOPES)` using the **existing** tuple
      `apps/api/services/contact_importer.py:53`
      (`(*GRAPH_WRITE_BLOCKING_SCOPES, "do_not_email", "do_not_sell")`, which resolves `"erased"`
      through `GRAPH_WRITE_BLOCKING_SCOPES`) — import it, do not redefine it, and do not edit
      `suppression.py` (Phase 4a is its sole owner).
- [ ] **C4.** Shared-store row-count assertion test (AC-9): snapshot counts of
      `beam_identity_graph`, `visitors`, `identified_visitors`, `visitor_emails` and the co-op
      tables; run a full create → expire → erase prospect lifecycle; assert every count is
      unchanged. The test must fail if a future edit adds a graph write.
- [ ] **C5.** Cross-workspace isolation test: workspace B cannot read, list, or infer workspace A's
      prospects.
      **Gate:** `DATABASE_URL=…localhost:5433… .venv/bin/python -m pytest
      tests/integration/test_workspace_backfill.py -q` → 0 failed.

### Step D — Outbound gate

- [ ] **D1.** Create `apps/api/services/outbound/__init__.py` (empty — it must import nothing, so
      that importing the gate cannot transitively pull in `settings`) and
      `apps/api/services/outbound/prospect_gate.py` with module constants
      `ALLOWED_COUNTRIES = frozenset({"US"})`, `HARD_BLOCKED = frozenset({"DE", "VN"})`,
      `EU_EEA_OFF = True`, and a **pure** `is_sendable_prospect(...) -> bool` taking plain values
      (verification result, lifecycle state, country, `expires_at`, `now`, tombstone boolean, local
      part) — no DB session, no ORM object, no I/O. Refusal order: tombstone → hard-blocked country
      → non-US/unknown country → expired → lifecycle not `verified` → verification not passing →
      role address. Returning `True` requires every check to pass; there is no override parameter,
      flag, or role.
- [ ] **D2.** AST purity test in `tests/unit/test_prospect_gate.py`: parse
      `prospect_gate.py` with `ast` and assert **no** `import`/`from` statement names `config`,
      `settings`, `os`, or `httpx`. This is the enforcement mechanism for AC-11's "no override can
      exist" — a settings read is the only way an override could be introduced. Model the test on
      the existing AST tripwire at `tests/unit/test_agent_origin_exclusion.py:236-246`.
- [ ] **D3.** **Append** to the existing `tests/unit/test_outbound_identity_gate.py`: assert that
      every `outbound:*` provider string returns `False` from `is_emailable_identity`. Signature
      confirmed at `apps/api/services/identity_classification.py:119` —
      `is_emailable_identity(provider, source_agent_visit_id=None, is_abuse_flagged=False)`; the
      shipped tripwire requires all three arguments at every call site, so the new test **must**
      pass all three. Also assert `identity_level("outbound:hunter") is None` (the strings are in
      neither `COMPANY_LEVEL_PROVIDERS` :34 nor `PERSON_LEVEL_PROVIDERS` :15). Add
      `pytestmark = pytest.mark.unit` to the file if Phase 0's hook has not yet landed.
      **Do not modify or delete any existing assertion in this file.**
- [ ] **D4.** Confirm `apps/api/services/identity_classification.py` and
      `tests/unit/test_agent_origin_exclusion.py` are byte-unchanged at the end of the phase
      (`git diff --stat` empty).
      **Gate:** `.venv/bin/python -m pytest tests/unit/test_prospect_gate.py
      tests/unit/test_outbound_identity_gate.py tests/unit/test_agent_origin_exclusion.py -q` → 0 failed.

### Step E — Flag + isolation + closeout

- [ ] **E1.** Add exactly one line to `apps/api/config.py`:
      `outbound_prospecting_enabled: bool = False  # master switch for the outbound surface`,
      matching the style at :293 (`site_ingest_limit_enabled`). Do **not** open the
      `## ─── Outbound prospecting ───` block — Phase 2 is its sole owner.
- [ ] **E2.** Flag-OFF test: every outbound route 404s and no scheduler job is registered.
      **And** flag-ON gate run against real local Postgres/Redis — flag-OFF-only evidence is
      vacuous; this repo has been burned twice (ip-org G8/G10, and the icp_fit silent no-op that
      survived 4 PVL cycles and 2 EVL passes on flag-OFF evidence alone).
- [ ] **E3.** Write the backlog stub
      `process/features/outbound-prospecting/backlog/team-seats-docstring-drift_NOTE_05-09-26.md` (already created at the 05-09-26 arbitration — Step E3 verifies and extends it, it does not re-create it)
      recording that `models/team_member.py:4` and `services/team.py:4` claim "no workspace entity"
      and must be amended once the team-seats feature commits.
- [ ] **E4.** Assemble the high-risk evidence pack (see below) and attach it to the phase report.
- [ ] **E5.** Full-lane regression (unit unmarked + integration), recorded verbatim. Commit via
      `vc-git-manager` before Phase 2.

---

## High-Risk Evidence Pack

Required before EXECUTE is considered complete (`vc-risk-evidence-pack`; risk classes present:
**schema/data migration** and **auth/tenancy**). Manual-first — no hook substitutes for it.

1. **Migration reversibility artifact.** Terminal transcript of the disposable-PG up → down → up
   from an EMPTY DB, including `alembic heads` before and after (single head, no branching).
2. **Backfill arithmetic artifact.** `SELECT count(*) FROM users`, `SELECT count(*) FROM workspaces`,
   `SELECT count(*) FROM sites WHERE workspace_id IS NULL`, and
   `SELECT owner_user_id, count(*) FROM workspaces GROUP BY 1 HAVING count(*) > 1` (must be empty)
   — run against a DB seeded with users that have 0, 1, and many sites.
3. **Tenancy denial artifact.** The route-sweep test output showing 404 (never 403) for every
   outbound route with a foreign workspace id, plus the viewer-cannot-do-owner-action case.
4. **Wall-integrity artifact.** Before/after row counts of `beam_identity_graph`, `visitors`,
   `identified_visitors`, `visitor_emails` and the co-op tables across a full prospect lifecycle.
5. **Frozen-surface artifact.** `git diff --stat` proving `identity_classification.py`,
   `test_agent_origin_exclusion.py`, and all five team-seats files are unmodified.

**Auto-stop:** if any artifact cannot be produced, the phase does not reach ✅ VERIFIED —
🧪 TESTING at best, with the missing artifact named.

---

## Test Plan (vc-test-coverage-plan output)

**Context chain loaded (Part A):** `process/context/all-context.md` →
`process/context/tests/all-tests.md` (full router). Chain-specific facts that shape this phase's
tiers: (i) the integration lane needs local Postgres `:5433` + Redis `:6379`, detected with
`lsof -nP -iTCP -sTCP:LISTEN | grep -E '5433|6379'` and **never** `which docker`; (ii)
`tests/conftest.py` builds its schema with `create_all` and **never runs alembic**, so a
migration-only artifact (index, constraint, column) is invisible to the integration lane — the
disposable-PG round-trip is the only thing that proves the migration; (iii) all pytest runs share
one `retarget_agent_test` DB (`conftest.py:26`), so a peer-proof run needs a disposable Postgres
**and** a disposable Redis, both DSNs pinned inline; (iv) `ASGITransport` does not run lifespan.
Existing blast-radius test files discovered: `tests/unit/test_outbound_identity_gate.py` (exists,
append-only), `tests/unit/test_agent_origin_exclusion.py` (the AST tripwire model, frozen),
`tests/conftest.py`, `tests/integration/test_team_members.py` (read-only, untracked — the role-matrix
fixture precedent).

### Area: migration + backfill (`apps/api/migrations/versions/<rev>_…`)

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Hybrid | `migration_round_trip_empty_db` | Disposable PG block in §Exit Gate — **precondition:** a disposable `postgres:16-alpine` on a non-5433 port; DSN pinned inline | The migration applies from EMPTY and reverts cleanly, single head | Behaviour against production data volume |
| Fully-Automated | `workspace_backfill_one_default_per_user_all_sites_reparented` | `DATABASE_URL=…localhost:5433… .venv/bin/python -m pytest tests/integration/test_workspace_backfill.py -q` | One workspace per user, all sites re-parented, no duplicates | The migration SQL itself (conftest uses `create_all`, never alembic) — that is the Hybrid row's job |
| Fully-Automated | `existing_integration_lane_unchanged` | `DATABASE_URL=…localhost:5433… .venv/bin/python -m pytest tests/ -m integration -q` | AC-2's "no pre-existing site-scoped test changes outcome" | — |

Failing stub (A4/A5 is Hybrid — no stub required). Failing stub for the automated row:
```
test("should workspace_backfill_one_default_per_user_all_sites_reparented", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: workspace_backfill_one_default_per_user_all_sites_reparented")
})
```

### Area: `apps/api/services/workspace_access.py` (tenancy)

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-Automated | `workspace_foreign_id_404_never_403` | `DATABASE_URL=…localhost:5433… .venv/bin/python -m pytest tests/integration/test_workspace_tenancy.py -q` | No route leaks workspace existence | That a *future* route added without the dependency is covered — hence the runtime route sweep below |
| Fully-Automated | `outbound_route_sweep_all_routes_404_on_foreign_id` | same suite; enumerates the router's route table at runtime | Every currently-registered outbound route, including later phases', is covered | Routes mounted outside the outbound router |
| Fully-Automated | `workspace_team_role_min_role_matrix` | same suite | viewer/member/owner precedence matches `ROLE_ORDER`; a viewer cannot perform an owner-only action | That team-seat semantics themselves are correct (owned by the team-seats feature) |
| Fully-Automated | `concurrent_default_workspace_mint_yields_one` | same suite | The unique constraint + savepoint retry in B1 holds | Behaviour under real production concurrency |

Failing stubs:
```
test("should workspace_foreign_id_404_never_403", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: workspace_foreign_id_404_never_403")
})
test("should outbound_route_sweep_all_routes_404_on_foreign_id", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: outbound_route_sweep_all_routes_404_on_foreign_id")
})
test("should workspace_team_role_min_role_matrix", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: workspace_team_role_min_role_matrix")
})
```

### Area: `apps/api/models/prospect.py` (the wall)

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-Automated | `prospect_flow_leaves_shared_stores_untouched` | `DATABASE_URL=…localhost:5433… .venv/bin/python -m pytest tests/integration/test_workspace_backfill.py -q` | AC-9 — no shared-store row count moves across a full lifecycle | The full search→verify→send journey (Phases 2–4a extend this same test) |
| Fully-Automated | `cross_workspace_prospect_isolation` | same suite | Workspace B cannot read or infer A's prospects | — |
| Fully-Automated | `prospects_table_has_no_site_id_column` | same suite; introspect `Prospect.__table__.columns` | The hard safety constraint "no outbound table carries `site_id`" is mechanically enforced, not conventional | Later phases' tables — each must add its own assertion |
| Fully-Automated | `erasure_tombstone_blocks_remint` | same suite | AC-10's tombstone half, reusing `SuppressionEntry(scope="erased")` | That the tombstone is non-enumerable via `/privacy` — see §Missing test areas |

Failing stubs:
```
test("should prospect_flow_leaves_shared_stores_untouched", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: prospect_flow_leaves_shared_stores_untouched")
})
test("should prospects_table_has_no_site_id_column", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: prospects_table_has_no_site_id_column")
})
test("should erasure_tombstone_blocks_remint", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: erasure_tombstone_blocks_remint")
})
```

### Area: `apps/api/services/outbound/prospect_gate.py` (the gate)

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-Automated | `jurisdiction_gate_matrix_us_allow_de_vn_refuse_eu_off` | `.venv/bin/python -m pytest tests/unit/test_prospect_gate.py -q` | AC-11's storage-side matrix incl. NULL country ⇒ excluded | The send-time re-check (Phase 4a) |
| Fully-Automated | `prospect_gate_imports_no_settings` (AST) | same suite | No override can exist — the enforcement mechanism for "no flag, setting or role permits DE/VN" | That a future phase does not add a settings read — the test itself is the standing guard |
| Fully-Automated | `prospect_ttl_expiry_blocks_gate` | same suite | AC-10's expiry half | The nightly delete sweep (Phase 2) |
| Fully-Automated | `outbound_provider_strings_never_emailable` | `.venv/bin/python -m pytest tests/unit/test_outbound_identity_gate.py -q` | AC-8 — `outbound:*` returns False from the **shipped, unmodified** guard, all three args passed | — |
| Fully-Automated | `identity_classification_byte_unchanged` | `git diff --stat apps/api/services/identity_classification.py tests/unit/test_agent_origin_exclusion.py` → empty | AC-8's "the existing gate test is not edited to pass" | — |

Failing stubs:
```
test("should jurisdiction_gate_matrix_us_allow_de_vn_refuse_eu_off", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: jurisdiction_gate_matrix_us_allow_de_vn_refuse_eu_off")
})
test("should prospect_gate_imports_no_settings", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: prospect_gate_imports_no_settings")
})
test("should outbound_provider_strings_never_emailable", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: outbound_provider_strings_never_emailable")
})
```

### Area: flag isolation

| Tier | Scenario | Command / Steps | What it proves | What it does NOT prove |
|---|---|---|---|---|
| Fully-Automated | `outbound_flag_off_all_routes_404` | `DATABASE_URL=…localhost:5433… .venv/bin/python -m pytest tests/integration/test_workspace_tenancy.py -q` | AC-19's flag-off half — zero surface | Anything about behaviour with the flag ON (that is the point) |
| Fully-Automated | `outbound_workspace_zero_sites_routes` (flag **ON**, real PG+Redis) | same suite with the flag monkeypatched ON | AC-1 backend leg; and that the phase is not vacuously proven flag-OFF-only | The browser leg — see Known-Gap |
| Known-Gap | AC-1 browser leg: "outbound-only onboarding hides pixel step" | — | — | Blocked on the repo-wide **Playwright DB fixture-seeding** gap (`process/context/tests/all-tests.md` §Known Gaps; precedent stub `privacy-hold-clear-e2e-auth-harness_NOTE_09-08-26.md`). Note the naming correction made at the 05-09-26 arbitration (log item D2): `apps/web/e2e/auth.setup.ts` DOES provide an authed session, so "Clerk auth-harness" is a misnomer — the missing piece is seeded DB state. Shared stub: `backlog/playwright-db-fixture-seeding_NOTE_05-09-26.md`. **Not** an environment excuse — a named, pre-existing infrastructure gap. Backlog stub required; the AC-1 gate stays **CONDITIONAL**, not PASS. The UI this leg would exercise is Phase 3's, so the natural owner is Phase 3. |

Failing stub:
```
test("should outbound_flag_off_all_routes_404", () => {
  throw new Error("NOT IMPLEMENTED — TDD stub for: outbound_flag_off_all_routes_404")
})
```

### Gap resolution options

| Gap | Resolution options |
|---|---|
| AC-1 browser leg (Playwright DB fixture seeding) | **A)** Build the shared Playwright DB seeding harness — multi-day, repo-wide, far outside this phase. **B)** Infra: per-spec seed fixture — adds a test-only surface to a flag-gated API; rejected. **C)** Accept as Known-Gap — chosen, with the AC-1 gate held CONDITIONAL and the backend leg Fully-Automated so AC-1 is not vacuously green. **D)** Backlog stub `process/features/outbound-prospecting/backlog/playwright-db-fixture-seeding_NOTE_05-09-26.md` in the program task folder — **also chosen** (the vacuous-green ban requires a stub for any Known-Gap on developed behaviour). |
| `gen_random_uuid()` availability (A4) | **A)** Confirm in phase RESEARCH against the actual PG version — chosen. **B)** Generate UUIDs in Python and insert per row — the fallback if A fails; slower but version-independent. **C)** Accept as known-gap — rejected: a migration that fails on apply is not an acceptable residual. **D)** — |
| `/privacy` endpoint may enumerate the `erased` scope (INNOVATE risk row) | **A)** Add an assertion to this phase's tenancy suite that no endpoint lists suppression rows — ~20 min, chosen. **B)** — **C)** — **D)** If an enumerating endpoint is found, backlog stub + surface to Phase 4a (sole owner of `suppression.py`); Phase 1 must not edit that file. |
| Integration lane cannot see migration-only artifacts (`create_all`, never alembic) | **A)** Declare every constraint in **both** the migration and the model's `__table_args__` with textually identical predicates — the engage-learning `_DEDUP_PREDICATE` pattern from `all-tests.md`. Chosen and mandatory for the `owner_user_id` unique and the `(workspace_id, email_bidx)` unique. **B)** Make the integration lane run alembic — out of scope. **C)** — **D)** — |

### Missing test areas

| Area | Why untestable in this plan | Resolution chosen |
|---|---|---|
| Production migration apply | Prod DDL is a program hard stop; Railway auto-applies on push | Operator step, deliberately outside every phase gate; recorded in the phase report as a standing warning |
| Full search → verify → send journey (AC-9's complete form) | Requires Phases 2–4a | Phase 1 ships the row-count assertion harness; later phases extend the same test |
| Send-time jurisdiction and suppression re-check (AC-11, AC-17) | No send path exists yet | Phase 4a |
| `NOT NULL` on `sites.workspace_id` | Deliberately deferred until a steady-state test asserts zero NULLs | Later migration; recorded in §Scope out-of-scope |

---

## Phase Completion Rules

- Code-complete with gates unrun = 🔨 CODE DONE, never ✅ VERIFIED.
- High-risk class ⇒ all five evidence-pack artifacts in the phase report before ✅ VERIFIED.
- Every gate command pins `DATABASE_URL` to `localhost` or a disposable DSN. A bare alembic
  invocation from the repo root reads `.env` and applies to **Supabase PROD**
  (`apps/api/migrations/env.py` has no local-host guard — it only adjusts pooler connect args at
  :44). This is the single most dangerous command in this phase.
- Flag-ON evidence against real Postgres/Redis is mandatory. Flag-OFF-only evidence is vacuous.
- ✅ VERIFIED only after user confirmation.

---

## Acceptance Criteria (phase-level)

1. The migration applies from an EMPTY database and reverts cleanly; after apply,
   `count(workspaces) == count(users)`, every user has exactly one, and no site owned by a user has
   a NULL `workspace_id`.
2. Zero pre-existing site-scoped tests change outcome (integration-lane parity with the Phase 0
   baseline).
3. A foreign workspace id returns 404 — never 403 — on every registered outbound route; a viewer
   cannot perform an owner-only action.
4. A full prospect create → expire → erase lifecycle leaves `beam_identity_graph`, `visitors`,
   `identified_visitors`, `visitor_emails` and the co-op tables with unchanged row counts.
5. `prospects` and `prospect_provenance` have no `site_id` column.
6. `is_emailable_identity` source and its tests are byte-unchanged; every `outbound:*` string
   returns False from it.
7. `prospect_gate.py` imports no `settings`, asserted by AST.
8. With the flag off, no outbound route is registered and no scheduler job exists.

---

## Exit Gate

```bash
# 0. Re-derive the LIVE head first — never trust a written-down hash
DATABASE_URL=postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent \
  .venv/bin/python -m alembic -c apps/api/alembic.ini heads
# Expected: exactly one head; chain the new migration onto it

# 1. Live migration round-trip on a DISPOSABLE Postgres from an EMPTY DB
#    (never the dev DSN, never .env — bare alembic hits Supabase PROD)
export DISPOSABLE_DSN=postgresql+asyncpg://postgres:postgres@localhost:<disposable-port>/beam
DATABASE_URL=$DISPOSABLE_DSN .venv/bin/python -m alembic -c apps/api/alembic.ini upgrade head
DATABASE_URL=$DISPOSABLE_DSN .venv/bin/python -m alembic -c apps/api/alembic.ini downgrade <prev-rev>
DATABASE_URL=$DISPOSABLE_DSN .venv/bin/python -m alembic -c apps/api/alembic.ini upgrade head
DATABASE_URL=$DISPOSABLE_DSN .venv/bin/python -m alembic -c apps/api/alembic.ini heads
# Expected: clean both directions, single head, no branching

# 2. Unit lane — gate purity + guard freeze.
#    Explicit paths, NOT `-m unit` alone, until Phase 0 is VERIFIED (see Phase 0 §Umbrella TEST GATES note)
.venv/bin/python -m pytest tests/unit/test_prospect_gate.py \
  tests/unit/test_outbound_identity_gate.py tests/unit/test_agent_origin_exclusion.py -q
# Expected: 0 failed

# 3. Whole-phase unit regression — UNMARKED lane
.venv/bin/python -m pytest tests/unit -q
# Expected: 0 failed

# 4. Integration lane, flag ON, real local PG + Redis
#    Precondition check FIRST (never `which docker` — it lies on this machine):
lsof -nP -iTCP -sTCP:LISTEN | grep -E '5433|6379'
DATABASE_URL=postgresql+asyncpg://retarget:retarget_dev@localhost:5433/retarget_agent_test \
  .venv/bin/python -m pytest tests/ -m integration -q
# Expected: 0 failed, no delta vs the Phase 0 baseline

# 5. Frozen-surface proof
git diff --stat apps/api/services/identity_classification.py \
  tests/unit/test_agent_origin_exclusion.py apps/api/models/team_member.py \
  apps/api/routers/team.py apps/api/services/team.py apps/api/schemas/team.py \
  apps/web/src/lib/use-site-role.ts
# Expected: empty output

# 6. Plan artifact validators
node .claude/skills/vc-generate-plan/scripts/validate-plan-artifact.mjs \
  process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-01-workspace-prospect-store_PLAN_05-09-26.md
node .claude/skills/vc-generate-phase-program/scripts/validate-phase-stub.mjs \
  process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-01-workspace-prospect-store_PLAN_05-09-26.md
```

- All checklist items checked; phase report written; all five high-risk evidence-pack artifacts attached.

---

## Blockers That Would Justify BLOCKED Status

- The team-seats feature lands mid-phase and touches `Site` in a conflicting way. Mitigation: this
  phase edits none of its five files; re-derive the head and re-run. Only a genuine conflict in
  `models/site.py` is a blocker.
- The alembic head moves under the phase. Mitigation: re-chain `down_revision` onto the live head;
  never force-merge, never create a second head (see the concurrent-migration memory note).
- `verify_workspace_access` cannot reuse `get_membership_role` without editing a team-seats file →
  **surface, do not edit**.
- Local Postgres/Redis genuinely down (`lsof` on `:5433`/`:6379` returns nothing) — daemon down is
  a user/GUI action, not something an agent performs. "needs-container" alone is not a valid
  deferral in this repo.

---

## Phase Loop Progress

Orchestrator reads this before deciding which subagent to spawn next. The canonical 7-step inner loop
`R → I → P → PVL → E → EVL → UP` SKIPS SPEC.

- [ ] 1. RESEARCH — research-agent: prior phase reports read; test context loaded; plan drift checked
- [ ] 2. INNOVATE — innovate-agent: approach decided; Decision Summary written
- [ ] 3. PLAN-SUPPLEMENT — plan-agent: existing phase plan updated (or "n/a — research clean")
- [ ] 4. PVL — vc-validate-agent: full V1-V7; validate-contract written
- [ ] 5. EXECUTE — all checklist items done; per-section test gates green
- [ ] 6. EVL — all EVL gates green; follow-up stubs registered; EVL HANDOFF SUMMARY written
- [ ] 7. UPDATE PROCESS — phase report written, umbrella state updated, commit done

**Validate-contract required before execute.** A placeholder `## Validate Contract` blocks EXECUTE.

---

## Strategy Recommendation (vc-agent-strategy-compare, per-phase)

Score 6/7 — S1 (multi-package: models, services, routers, migrations, tests), S2 (schema **and**
auth), S4 (phase program), S6 (high-risk class: schema/migration + auth/tenancy), S7 (20 files) all
present; S3 no (INNOVATE already locked shape A); S5 no. **Recommended: sequential, a single
`vc-execute-agent` (opus)** — the migration, the access function, the models and the gate are one
coherent transactional change; splitting them across agents editing `site.py` / the migration
concurrently risks a second alembic head, the exact failure the concurrent-migration memory note
records. Model: opus (source-touching, high-risk).

PVL fan-out: **3 parallel `vc-validate-agent` legs (fable)** — (1) migration reversibility and
backfill arithmetic, (2) tenancy adversarially framed as "prove a foreign workspace id leaks", (3)
wall integrity (AC-8/AC-9) framed as "prove a prospect reaches a shared store". The adversarial
framing is deliberate: on this repo it has twice found the top defect that non-adversarial cycles
missed (`validate-agent-no-agent-tool-needs-external-fanout` memory note). The high-risk evidence
pack is manual-first regardless of strategy.

Rejected: parallel execute agents (same files, migration-head hazard); agent team (no mid-run
coordination need once the plan and registry are locked); workflow (single coherent change).

---

## Touchpoints

| File | Anchor | What is touched |
|---|---|---|
| `apps/api/models/workspace.py` | — | new — `Workspace` |
| `apps/api/models/prospect.py` | — | new — `Prospect`, `ProspectProvenance` |
| `apps/api/models/site.py` | class `Site` :11; `user_id` :16 stays untouched | add `workspace_id` + index |
| `apps/api/models/api_usage.py` | class `ApiUsageLog` :11; `__table_args__` :28-32 unchanged | add nullable `workspace_id` |
| `apps/api/migrations/versions/<rev>_add_workspaces_and_prospects.py` | style model: `a2d5f9c31e07_add_team_members.py` | new — the single Phase 1 migration |
| `apps/api/services/workspace_access.py` | mirrors `dependencies.py:32-63` | new |
| `apps/api/services/outbound/__init__.py`, `prospect_gate.py` | — | new; the gate imports no `settings` |
| `apps/api/schemas/workspace.py`, `apps/api/routers/workspaces.py` | — | new |
| `apps/api/main.py` | router mounts | append one flag-gated mount |
| `apps/api/config.py` | style model `site_ingest_limit_enabled` :293 | one line |
| `apps/api/routers/sites.py` | `create_site` :101; true-create path after :166 | one lazy-mint call (see Conflicts item 3) |
| **read-only** `apps/api/models/team_member.py` | `ROLE_ORDER` :42 | import only |
| **read-only** `apps/api/services/team.py` | `get_membership_role` :49 | import only |
| **read-only** `apps/api/dependencies.py` | `verify_site_access` :32-63 | pattern reference only |
| **read-only** `apps/api/services/contact_importer.py` | `SUPPRESSED_SCOPES` :53 | import only |
| **read-only** `apps/api/services/suppression.py` | `is_email_suppressed_any` :28 | import only (Phase 4a is sole owner) |
| **read-only** `apps/api/services/identity_classification.py` | `is_emailable_identity` :119 | frozen |
| **read-only** `apps/api/models/visitor_email.py` | `email_ciphertext`/`email_bidx` :67-68 | PII pattern reference |

---

## Public Contracts

**New (HTTP):** `GET /api/v1/workspaces`, `GET /api/v1/workspaces/{workspace_id}`, `PATCH
/api/v1/workspaces/{workspace_id}` (owner-only fields: postal address). All flag-gated — with the
flag off the router is never mounted, so every path is 404 by absence. Every denial is **404, never
403**.

**New (internal):**
- `verify_workspace_access(db, workspace_id, user, min_role="member") -> Workspace` — raises
  `HTTPException(404)` on every denial.
- `get_or_create_default_workspace(db, user) -> Workspace` — idempotent per owner.
- `is_sendable_prospect(...) -> bool` — pure; no session, no settings, no override parameter.

**Schema (additive only):** three new tables (`workspaces`, `prospects`, `prospect_provenance`), two
new nullable columns on existing tables (`sites.workspace_id`, `api_usage_logs.workspace_id`), and
`workspaces.icp_definition` JSONB NULL — carried for Phase 3 per the 05-09-26 arbitration (C4); Phase
1 neither reads nor writes it. **No column dropped, no type altered, no NOT NULL added, no existing
index changed.**

**Unchanged (asserted by tests, not by convention):** `is_emailable_identity` signature and
semantics (`identity_classification.py:119`); `verify_site_access`; `Site.user_id`; every existing
site-scoped endpoint; `ROLE_ORDER`; `get_membership_role`; `is_email_suppressed_any`; every inbound
counter and budget.

**Exported constants:** `ALLOWED_COUNTRIES`, `HARD_BLOCKED`, `EU_EEA_OFF` from
`services/outbound/prospect_gate.py`. Later phases import them; **no phase may add an override
path**, and the AST purity test is what makes that mechanical rather than aspirational.

---

## Verification Evidence

| Gate / Scenario | Strategy | Proves SPEC criterion |
|---|---|---|
| Disposable-PG up → down → up from an EMPTY DB, `alembic heads` single — `migration_round_trip_empty_db` | Hybrid (precondition: disposable `postgres:16-alpine`, DSN pinned inline) | AC-2 |
| `pytest tests/integration/test_workspace_backfill.py -q` — `workspace_backfill_one_default_per_user_all_sites_reparented` (users with 0, 1, many sites; no duplicate owner) | Fully-Automated | AC-2 |
| `pytest tests/ -m integration -q` — `existing_integration_lane_unchanged` vs the Phase 0 baseline | Fully-Automated | AC-2 |
| `pytest tests/integration/test_workspace_tenancy.py -q` — `workspace_foreign_id_404_never_403` | Fully-Automated | AC-3 |
| Same suite — `outbound_route_sweep_all_routes_404_on_foreign_id` (routes enumerated from the live route table) | Fully-Automated | AC-3 |
| Same suite — `workspace_team_role_min_role_matrix` (viewer cannot do an owner-only action) | Fully-Automated | AC-3 |
| Same suite — `concurrent_default_workspace_mint_yields_one` | Fully-Automated | AC-2 |
| `pytest tests/unit/test_outbound_identity_gate.py -q` — `outbound_provider_strings_never_emailable` (all three args passed, per the shipped tripwire) | Fully-Automated | AC-8 |
| `git diff --stat` on `identity_classification.py` + `test_agent_origin_exclusion.py` → empty — `identity_classification_byte_unchanged` | Fully-Automated | AC-8 |
| `pytest tests/unit/test_prospect_gate.py -q` — `prospect_gate_is_separate_from_identity_gate` | Fully-Automated | AC-8 |
| `pytest tests/integration/test_workspace_backfill.py -q` — `prospect_flow_leaves_shared_stores_untouched` (before/after row counts on graph, visitors, identified_visitors, visitor_emails, co-op) | Fully-Automated | AC-9 |
| Same suite — `cross_workspace_prospect_isolation` | Fully-Automated | AC-9 |
| Same suite — `prospects_table_has_no_site_id_column` (column introspection) | Fully-Automated | AC-9 |
| Same suite — `erasure_tombstone_blocks_remint` (reuses `SuppressionEntry(scope="erased")`) | Fully-Automated | AC-10 |
| `pytest tests/unit/test_prospect_gate.py -q` — `prospect_ttl_expiry_blocks_gate` | Fully-Automated | AC-10 |
| Same suite — `jurisdiction_gate_matrix_us_allow_de_vn_refuse_eu_off` (incl. NULL country ⇒ excluded) | Fully-Automated | AC-11 |
| Same suite — `prospect_gate_imports_no_settings` (AST import scan) | Fully-Automated | AC-11 |
| `pytest tests/integration/test_workspace_tenancy.py -q` — `outbound_flag_off_all_routes_404` | Fully-Automated | AC-19 |
| Same suite, flag monkeypatched **ON** against real local PG+Redis — `outbound_workspace_zero_sites_routes` | Fully-Automated | AC-1 (backend leg) |
| e2e `outbound-only onboarding hides pixel step` | **Known-Gap** — blocked on the repo-wide Playwright DB fixture-seeding gap; shared stub `backlog/playwright-db-fixture-seeding_NOTE_05-09-26.md`; AC-1 gate stays **CONDITIONAL**, never PASS on this row alone | AC-1 (browser leg) |

---

## Test Infra Improvement Notes

1. **`create_all` hides migration-vs-model drift.** `tests/conftest.py` builds the schema with
   `create_all` and never runs alembic, so a unique constraint or index declared only in the
   migration is invisible to the integration lane — and if an `ON CONFLICT` ever relies on it, the
   result is a silent no-op (coop F-B, the icp_fit bulk write). Mitigation adopted here: declare
   both uniques in the model's `__table_args__` **and** the migration, with textually identical
   predicates, following the shared-constant pattern from engage-learning Phase 1.
2. **Disposable-PG round-trip ergonomics.** There is no scripted recipe for "spin a disposable
   `postgres:16-alpine`, run up/down/up, tear down". Every phase with a migration re-derives it by
   hand. Candidate: a `scripts/migration-roundtrip.sh` with a fail-closed non-localhost DSN guard
   (mirroring `scripts/refresh_ip_org.py`'s guard). Record as a follow-up, do not build here.
3. **`apps/api/migrations/env.py` has no local-host guard.** It only adjusts pooler connect args
   for Supabase (:44). Any bare alembic invocation applies to PROD. `scripts/refresh_ip_org.py`
   already has the fail-closed guard pattern; porting it to `env.py` is a standing open follow-up
   (`process/features/visitors-identity/backlog/ip-org-followups_NOTE_07-08-26.md`). This phase
   mitigates by convention only — every command pins the DSN — which is weaker than a guard.
4. **No repo-wide "outbound table has no `site_id`" tripwire.** Phase 1 asserts it for its own two
   tables. A parametrized AST/metadata tripwire over `services/outbound/**` models would make the
   constraint mechanical for Phases 2, 4a, 4b and 6. Candidate for Phase 2.
5. **Peer-proof runs need disposable Redis too.** PG-only isolation is insufficient — the
   integration lane also needs `:6379` (`all-tests.md`; command set in
   `engage-p1-g5-rerun-owed_NOTE_18-08-26.md`).

---

## Resume and Execution Handoff

1. **Selected plan file path:** `process/features/outbound-prospecting/active/outbound-prospecting_02-09-26/phase-01-workspace-prospect-store_PLAN_05-09-26.md`
2. **Last completed step:** outer PLAN — stub fleshed out to a full COMPLEX phase plan (05-09-26). No code written. No checklist item started. Phase 0 has not run.
3. **Validate-contract status:** pending — `## Validate Contract` is a placeholder; EXECUTE is blocked until vc-validate-agent writes it. The high-risk evidence pack is additionally required.
4. **Supporting context loaded:** `process/context/all-context.md`; `process/context/tests/all-tests.md` (full routing chain); the program SPEC (AC-1/2/3/8/9/10/11/19); the INNOVATE decisions file (decisions 1, 2, 3, 9 + the reconciled Workspace proposal and backfill); `phase-blast-radius-registry.md` §Phase 1 and §Shared-File Arbitration; source reads of `dependencies.py`, `services/team.py`, `models/team_member.py`, `models/site.py`, `models/api_usage.py`, `models/suppression.py`, `services/suppression.py`, `services/contact_importer.py`, `services/identity_classification.py`, `routers/sites.py`, `migrations/env.py`, `a2d5f9c31e07_add_team_members.py`.
5. **Next step for a fresh agent:** spawn `vc-research-agent` for Phase 1 RESEARCH (loop step 1). First three research tasks, in order: (a) re-derive the **live** alembic head with the DSN pinned to localhost; (b) resolve the A4 `UNVERIFIED` `gen_random_uuid()` availability against the actual PG version; (c) re-check whether the team-seats feature has since committed, which flips the Phase 0 exit-gate branch and may move the head again.

---

## Handoff Notes for Later Phases

- Every outbound table from here on keys on `workspace_id` and carries **no** `site_id`. Add the
  column-introspection assertion for your own tables.
- `verify_workspace_access` is the single tenancy choke-point. Route every workspace id through it;
  never write an ad-hoc ownership check.
- `prospect_gate.py` stays settings-free forever. If your phase needs a configurable value near the
  gate, put it in the caller, not the gate module — the AST test will fail otherwise, by design.
- Phase 2 owns the full `## ─── Outbound prospecting ───` settings block; Phase 1 left exactly one
  flag line for it to append below.
- Phase 4a is the sole owner of `suppression.py`. Phase 1 only imports from it.

---

## Next Step

**ENTER VALIDATE MODE** for this phase plan (RIPER-5 PVL, loop step 4) after RESEARCH and INNOVATE
complete. `ENTER EXECUTE MODE` is illegal until `## Validate Contract` below is written **and** the
high-risk evidence pack requirements are accepted.

---

## Validate Contract

(placeholder — vc-validate-agent writes this section before EXECUTE)
