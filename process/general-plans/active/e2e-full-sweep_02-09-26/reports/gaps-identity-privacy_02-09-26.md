# Untested Edge Cases — Visitor Identity + Privacy Surface

Date: 02-09-26
Mode: RESEARCH (read-only adversarial sweep)
Scope: `identity_resolver.py`, `identity_signals.py`, `graph_erasure.py`, `company_resolver.py`,
`ip_org_lookup.py`, `ip_org_fusion.py`, `identity_classification.py`, `suppression.py`,
`visitor_aggregator.py` (sticky-flag paths), `routers/visitors.py`, `routers/webhooks.py`,
`routers/sites.py` (cascade only), models `visitor` / `beam_identity` / `identity_signal` /
`company_graph` / `visitor_email` / `suppression`.

11 findings, most severe first. Every entry is tied to a read code path; nothing is speculative
except where explicitly marked UNVERIFIED. A "checked and NOT a gap" section is at the end so the
negative results are on record too.

---

## 1. `POST /{site_id}/{visitor_id}/identify` bypasses the sticky `do_not_resolve` privacy hold entirely

**Severity: HIGH — privacy breach (GPC/DNT opt-out defeated; person becomes emailable + exportable)**

**Location:** `apps/api/routers/visitors.py:1150-1234` (`manual_identify_visitor`)

**The claim the code makes about itself, and why it is false.**
`identity_resolver.py:589-595` documents the `do_not_resolve` check as the *single choke point*:

> "A visitor who signaled Global Privacy Control / Do Not Track must NEVER be resolved to a real
> identity, regardless of caller (sweep, manual Identify button, or per-row endpoint)."

`manual_identify_visitor` never calls `resolve()`. It loads the visitor
(`visitors.py:1161-1170`), runs the erasure guard (`:1179-1206`), and writes the
`IdentifiedVisitor` directly (`:1216-1233`). **`visitor.do_not_resolve` is never read anywhere in
that handler.** `clear_privacy_hold`'s own docstring (`visitors.py:1108-1110`) then asserts:

> "It provides NO resolve/identify capability. Identify stays the existing `/resolve` endpoint,
> whose `if visitor.do_not_resolve:` short-circuit is unchanged — so a still-held row can never be
> bypassed."

That sentence is wrong for this route, which makes the entire privacy-hold-clear feature optional.

**Why it is currently untested.**
`tests/integration/test_privacy_hold_clear.py::test_integration_no_hold_bypass` (lines 188-217) is
the only "no bypass" test and it exercises `POST .../resolve` twice — never `/identify`.
`tests/integration/test_identity_write_erasure_guard.py` (T-W1…T-W8) *does* hit `/identify`, but
only against the suppression list (`GRAPH_WRITE_BLOCKING_SCOPES = ("erased", "do_not_process")`),
never against `Visitor.do_not_resolve`. The two guards are on different keys: GPC/DNT sets a
column on the visitor row; it writes no suppression entry, so the erasure guard cannot see it.

**Concrete failing scenario.**
1. Visitor `v-held` on site `S` sends `Sec-GPC: 1`. Ingest stamps `events.optout = true`.
2. Aggregator: `BOOL_OR(optout)` → `visitors.do_not_resolve = true`
   (`visitor_aggregator.py:325`, upsert `:241`).
3. No suppression row is created (GPC is not a suppression-list event).
4. Site owner: `POST /api/v1/visitors/S/v-held/identify {"email":"a@corp.com","full_name":"A"}`.
5. `is_email_suppressed_any(db, "a@corp.com", ("erased","do_not_process"))` → `False` → guard passes.
6. `IdentifiedVisitor(resolution_provider="manual", confidence_score=1.0)` is inserted;
   `visitor.identity_status = "identified"`.
7. `"manual" ∈ PERSON_LEVEL_PROVIDERS` (`identity_classification.py:26`) and the row carries no
   agent marker and no abuse flag, so `is_emailable_identity("manual", None, False)` is **True**.
   The opted-out person is now a valid campaign recipient and a valid CSV/CRM/ads export row.

**The exact test that would catch it.**
Lane: **integration**. File: `tests/integration/test_privacy_hold_clear.py`, inside
`TestClearPrivacyHold`.

```
async def test_integration_identify_refuses_a_held_visitor(...):
    # hold_setup already seeds v-held with do_not_resolve=True
    resp = await test_client.post(
        f"/api/v1/visitors/{site_id}/v-held/identify",
        json={"email": "a@corp.com", "full_name": "A"},
        headers=_auth(token),
    )
    assert resp.status_code in (409, 422)          # refused, not 200
    row = (await test_db.execute(select(IdentifiedVisitor).where(
        IdentifiedVisitor.site_id == site_id,
        IdentifiedVisitor.visitor_id == "v-held"))).scalar_one_or_none()
    assert row is None, "manual identify wrote an identity for a privacy-held visitor"
    # and the positive control: after clear-privacy-hold, the same call succeeds
```
The `row is None` assertion is the load-bearing one — a status-code-only test would pass against a
handler that 4xx'd *after* committing.

---

## 2. A fingerprint-only erasure writes no tombstone, so the cross-tenant graph row is silently re-created on the next visit

**Severity: HIGH — privacy breach + cross-tenant; erasure is not durable in exactly the case the module exists for**

**Location:** `apps/api/services/graph_erasure.py:225` (enqueue) and `:392` (sweep); write boundary
at `apps/api/services/identity_resolver.py:1359-1364`

**Mechanism.** Both tombstone writes are guarded by `if bidx:`. `bidx` comes from
`_collect_match_keys` (`graph_erasure.py:145-157`), which reads plaintext emails from
`identified_visitors` and `visitor_emails` **for the requesting tenant's own visitor row only**.
The write-boundary guard that prevents re-creation is keyed purely on email:

```python
blocked = getattr(visitor, "do_not_resolve", False) or await is_email_suppressed_any(
    self.db, email, GRAPH_WRITE_BLOCKING_SCOPES
)
```

So when a tenant erases a visitor it never identified, `bidx == []` → no `erased` tombstone is
ever written → the sweep still deletes the shared-graph rows by fingerprint
(`_graph_delete_stmt`, `:347-358`) → and the very next resolution anywhere re-inserts the row,
because nothing records that this person asked to be forgotten. The sweep *has* the deleted rows'
`email_bidx` values in hand and does not harvest them into a tombstone.

**Why it is currently untested.** `tests/integration/test_graph_erasure_flow.py::test_t_i6_erased_person_is_not_re_added_on_a_later_visit`
— the one test for this guarantee — calls `_seed_visitor(s, SITE_A, "v-t-i6", FP, EMAIL)`, i.e.
always seeds an email on the requesting tenant. Every other T-I test likewise seeds
`email_bidx_list=[email_hash(email)]`. **No test in the file constructs an erasure request with a
non-empty `fingerprint_list` and an empty `email_bidx_list`** — which is the ordinary cross-tenant
shape.

**Concrete failing scenario.**
1. Site B identifies fingerprint `FP` → `alice@corp.com`; `beam_identity_graph` row exists with
   `source_site_id = B`.
2. Site A only ever saw `FP` as an anonymous visitor — no `IdentifiedVisitor`, no `VisitorEmail`.
3. Alice files a deletion request with Site A. `DELETE /api/v1/visitors/A/v-1/data`.
4. `_collect_match_keys` → `fingerprints=["FP"]`, `bidx=[]`. `if bidx:` is False → **no tombstone**.
5. Sweep: `if bidx or fps` is True → `async with db.begin():` → `if bidx:` False (no tombstone
   again) → `_graph_delete_stmt([], ["FP"])` deletes Site B's row. Request marked `done`.
6. Alice visits Site C the next day. `_upsert_beam_identity` runs:
   `is_email_suppressed_any(db, "alice@corp.com", ("erased","do_not_process"))` → **False**, because
   no tombstone was ever written. The row is re-inserted, permanently, and is served to every tenant.

**The exact test that would catch it.**
Lane: **integration**. File: `tests/integration/test_graph_erasure_flow.py`, next to T-I6.

```
async def test_t_i6b_fingerprint_only_erasure_is_also_durable(sessions):
    async with sessions() as s:
        await _seed_visitor(s, SITE_A, "v-fp-only", FP, None)   # NO email on site A
        s.add(_graph_node(FP, EMAIL, SITE_B))                   # site B owns the identity
        await s.commit()
        await ge.enqueue_erasure(s, site_id=SITE_A, visitor_id="v-fp-only")
    await ge.run_graph_erasure_sweep()
    async with sessions() as s:
        assert await _count_graph(s, FP) == 0
        resolver = IdentityResolver(s, redis_client=None)
        await resolver._upsert_beam_identity(
            Visitor(site_id=SITE_C, visitor_id="v-return", fingerprint=FP, ...),
            {"email": EMAIL}, "pdl")
        assert await _count_graph(s, FP) == 0, "erased identity was re-added via the fp-only path"
```

---

## 3. A MERGED visitor's erasure collects no email blind index at all

**Severity: HIGH — GDPR erasure silently incomplete; endpoint still returns a 200 compliance receipt**

**Location:** `apps/api/services/graph_erasure.py:145-157` (`_collect_match_keys`) vs.
`apps/api/services/identity_resolver.py:1165-1189` (`_save_identified` merge branch)

**Mechanism.** When email-dedup fires, `_save_identified` writes **no `IdentifiedVisitor` row for
the merged visitor** — it sets `visitor.identity_status = "merged"` and
`visitor.canonical_visitor_id = canonical.visitor_id`, then returns the *other* visitor's row.
`_collect_match_keys` selects `IdentifiedVisitor.email WHERE visitor_id == <target>`, which is
empty for a merged visitor, and never follows `canonical_visitor_id` (unlike
`identity_resolver._identified_for_origin`, `:236-274`, which does follow exactly one hop). If the
identity arrived from a graph provider rather than a form, `visitor_emails` is empty too.

Same root cause as #2 but a distinct, independently reachable path — and here the person *is*
known to the requesting tenant, which makes the false receipt worse.

**Why it is currently untested.** `grep -l canonical_visitor_id tests/` returns
`test_imported_contact_filter.py`, `test_contact_import_merge.py`, `test_identity_coop_hook.py`,
`test_svid_reconcile.py`, `test_hot_contacts_query.py`, `test_promotion_sweep.py`,
`test_contact_import.py`, `test_hot_contacts.py` — **no erasure test at all**. Neither
`tests/unit/test_graph_erasure.py` nor `tests/integration/test_graph_erasure_flow.py` mentions
merges; every fixture seeds a direct `IdentifiedVisitor` on the erased visitor_id.

**Concrete failing scenario.**
1. Site A: visitor `v-old` identified as `bob@corp.com` (row exists).
2. Bob returns on a fresh client id as `v-new`; RB2B matches; `_save_identified` finds
   `existing_by_email` → `v-new.identity_status = "merged"`, `canonical_visitor_id = "v-old"`,
   **no row written for `v-new`**.
3. Bob asks Site A to delete him and the owner clicks delete on the row he can see — `v-new`.
4. `_collect_match_keys("A","v-new")` → `fingerprints=[fp2, fp3]`, `bidx=[]`.
5. No `erased` tombstone. `identity_signals` never purged (its delete is bidx-only, `:361-372`).
   The graph delete runs on fingerprints only.
6. Response: `{"status":"deleted", ..., "erasure_request":{"id":"…","status":"queued"}}` — a clean
   compliance receipt for an erasure that missed the email key entirely, and `bob@corp.com` remains
   fully live on `v-old`.

**The exact test that would catch it.**
Lane: **integration**. File: `tests/integration/test_graph_erasure_flow.py`.
Seed `v-old` with the identity, seed `v-new` with `identity_status="merged"` +
`canonical_visitor_id="v-old"`, enqueue erasure for `v-new`, then assert
`req.email_bidx_list == [email_hash(EMAIL)]` (the fix is for `_collect_match_keys` to follow the
canonical hop) and, after the sweep, that a `SuppressionEntry(scope="erased")` exists for that hash.
Asserting on `email_bidx_list` rather than on the sweep outcome is what makes this test
non-vacuous — the sweep currently "succeeds" while doing nothing.

---

## 4. `DELETE /{site_id}/{visitor_id}/data` reports `"status": "queued"` even when the enqueue failed

**Severity: HIGH — false compliance receipt; unrecoverable (no queue row exists to retry from)**

**Location:** `apps/api/routers/visitors.py:435-449` and `:484-489`

```python
erasure_request_id: str | None = None
try:
    req = await enqueue_erasure(db, site_id=site_id, visitor_id=visitor_id)
    erasure_request_id = str(req.id) if req is not None else None
except Exception as e:
    logger.warning("erasure_enqueue_failed", ...)
    await db.rollback()
...
return {..., "erasure_request": {"id": erasure_request_id, "status": "queued"}}
```

`"queued"` is a hardcoded literal on both paths. On the failure path the local deletes still run to
completion, so the visitor's own rows disappear (destroying the match keys) while the cross-tenant
rows survive with **no queue row and no retry handle** — the only trace is one `warning` log line.
The failure is permanent *and* unrecoverable, because the very rows that would let you re-derive
`bidx`/`fingerprint_list` were just deleted by the loop below.

**Why it is currently untested.** `tests/unit/test_graph_erasure.py::test_tombstone_write_failure_preserves_erasure_request`
covers the *inner* savepoint failure (`enqueue_erasure` still returns a row). No test makes
`enqueue_erasure` itself raise. `tests/integration/test_graph_erasure_flow.py::test_t_i3_delete_endpoint_is_not_an_existence_oracle`
and `test_t_i8_volume_marker_never_rejects_or_blocks_local_deletion` both exercise the happy path,
and T-I8's whole point is that the local delete proceeds — which is exactly the behaviour that makes
this failure silent.

**Concrete failing scenario.**
`_collect_match_keys` issues three SELECTs. Any one of them failing (a statement timeout under
load — `tests/integration/test_db_statement_timeout.py` shows this is a live concern; a transient
connection reset; or `erasure_requests` not yet migrated in an environment where the API is ahead
of the DB) raises out of `enqueue_erasure`. The handler swallows it, deletes
`resolution_logs → … → visitors`, commits, and answers 200 with `"status": "queued"`. The tenant's
compliance log records a completed erasure. Nothing ever touches `beam_identity_graph`.

**The exact test that would catch it.**
Lane: **integration**. File: `tests/integration/test_graph_erasure_flow.py`.

```
async def test_t_i11_enqueue_failure_is_not_reported_as_queued(user_client, monkeypatch):
    monkeypatch.setattr(ge, "enqueue_erasure", _raises(RuntimeError("boom")))
    resp = await user_client.delete(f"/api/v1/visitors/{SITE_A}/v-1/data")
    body = resp.json()["erasure_request"]
    assert body["id"] is None
    assert body["status"] != "queued", "endpoint claims a queued erasure that was never enqueued"
```
(Any honest value — `"failed"`, `"not_queued"` — passes; the point is that `id is None` and
`status == "queued"` must never co-occur. Note the existence-oracle constraint from T-I3 is not
violated: the status depends on *our* failure, not on whether a graph row exists.)

---

## 5. The `IntegrityError` upsert branch never re-stamps `is_abuse_flagged` — an abuse-derived identity becomes emailable

**Severity: HIGH — guardrail inversion in the unsafe direction (abuse-derived contact enters outreach)**

**Location:** `apps/api/services/identity_resolver.py:1271-1293` vs. the INSERT path at `:1195-1211`

The INSERT path explicitly copies the flag "in the SAME INSERT so there is no window where an
abuse-derived identity is durable and unmarked":

```python
is_abuse_flagged=bool(getattr(visitor, "is_abuse_flagged", False)),   # :1210
```

The conflict branch overwrites `email`, `full_name`, `city`, `region`, `country`,
`resolution_provider`, `confidence_score`, and `do_not_email` — and **never touches
`is_abuse_flagged`**. The comment above it says "Upsert semantics — overwrite the row with the
fresh result", but the abuse marker is not part of "the fresh result".

**Why it is currently untested.** `tests/integration/test_ingest_abuse_hardening.py` (≈470-545)
builds the strongest possible proof of the INSERT path — aggregate, re-fetch the visitor fresh from
the DB, run the real `_save_identified`, then assert
`identified.is_abuse_flagged is True` and `is_emailable_identity(...) is False`. It creates the
identity *for the first time*. The sibling `test_flagged_identity_never_emailable` (≈543-563)
constructs an `IdentifiedVisitor` by hand. **Neither exercises a `_save_identified` call against a
visitor that already has a row** — i.e. the `IntegrityError` branch is not covered for this field
at all.

**Concrete failing scenario.**
1. Visitor `v-1` on site `S` resolves cleanly at T0. `IdentifiedVisitor(is_abuse_flagged=False)`.
2. At T1 an ingest flood arrives from that fingerprint pool. `ingest_velocity` flags the events;
   the aggregator's sticky `visitors.is_abuse_flagged OR EXCLUDED.is_abuse_flagged`
   (`visitor_aggregator.py:242`) sets `visitors.is_abuse_flagged = true`.
3. The owner rejects the candidate (status → `anonymous`) and hits Retry, or the resolution sweep
   re-runs the row. `resolve()` → `_save_identified` → `db.add(identified)` → commit raises
   `IntegrityError` on `uq_identified_site_visitor`.
4. The conflict branch updates the row's email/name/provider/confidence. `row.is_abuse_flagged`
   stays `False`.
5. `is_emailable_identity(row.resolution_provider, row.source_agent_visit_id, row.is_abuse_flagged)`
   → `is_emailable_identity("rb2b", None, False)` → **True**. `campaign_sender.py:363` and
   `csv_exporter.py:84` both admit the row.

**The exact test that would catch it.**
Lane: **integration**. File: `tests/integration/test_ingest_abuse_hardening.py`, in the AC-4 class.

```
async def test_abuse_flag_propagates_on_the_conflict_upsert_path_too(test_db, test_site_id):
    # 1. clean identification creates the row (is_abuse_flagged False)
    # 2. flip visitors.is_abuse_flagged = True via the aggregator (not the ORM instance)
    # 3. re-fetch the visitor FRESH, call the real _save_identified again -> IntegrityError branch
    row = (await test_db.execute(select(IdentifiedVisitor).where(...))).scalar_one()
    assert row.is_abuse_flagged is True, "conflict-upsert branch dropped the abuse marker"
    assert is_emailable_identity(row.resolution_provider, row.source_agent_visit_id,
                                 row.is_abuse_flagged) is False
```

**UNVERIFIED sub-case:** `source_agent_visit_id` is dropped by the same branch. I could not
construct a reachable trace for it — the agent sweep only ever resolves synthetic `agent:<uuid>`
visitors (`agent_company_resolution.py:_get_or_create_synthetic_visitor`), so a human row and an
agent-marked row can never collide on `(site_id, visitor_id)`. Flagging it as a latent hazard
worth an assertion in the same test, not as a live defect.

---

## 6. Suppression gate asymmetry: an email captured against the `server_visitor_id` bypasses `_is_email_opted_out`

**Severity: MEDIUM-HIGH — privacy breach (do_not_process opt-out defeated on the form_capture path)**

**Location:** `apps/api/services/identity_resolver.py:211-216` vs. `:376-384`

The gate and the consumer disagree about which visitor ids own a captured email:

```python
# _is_email_opted_out — the resolve() gate (:211)
select(VisitorEmail.email).where(
    VisitorEmail.site_id == visitor.site_id,
    VisitorEmail.visitor_id == visitor.visitor_id,          # <- visitor_id ONLY
)

# _check_prior_signals Check 1 — the consumer (:376)
vid_candidates = [visitor.visitor_id]
if svid_c and svid_c != visitor.visitor_id:
    vid_candidates.append(svid_c)                           # <- visitor_id OR svid
select(VisitorEmail.email).where(VisitorEmail.visitor_id.in_(vid_candidates))
```

Check 1 will therefore *use* an email the gate cannot *see*. The comment at `:368-370` documents
exactly why the svid arm exists ("an email captured by an email-CLICK redirect binds to the svid
before the person's first pixel visit") — that same case is precisely the blind spot.
`_graph_node_by_email` (`:1422-1450`), which Check 1 then calls, performs no suppression check of
its own either.

**Why it is currently untested.** `tests/unit/test_svid_reconcile.py` covers the svid *reconcile*
path (Check 0), which does have its own guard (`_email_suppressed` at `:340`). No test in
`tests/unit/` or `tests/integration/` combines an svid-bound `VisitorEmail` row with a
`do_not_process` suppression entry; `tests/integration/test_optout_flow.py` and
`test_suppression_list.py` exercise the direct-visitor_id case only.

**Concrete failing scenario.**
1. Site `S` emails `carol@corp.com`; she clicks the tracked link. The redirect handler writes
   `VisitorEmail(site_id=S, visitor_id="svid-42", email="carol@corp.com")`.
2. Carol files a GDPR Do-Not-Process request. `add_suppression(scope="do_not_process")` writes the
   entry and cascades — but `_cascade_suppress` (`suppression.py:83-90`) matches
   `VisitorEmail.email == norm` to build `pairs`, then only sets `do_not_resolve` on
   `(S, "svid-42")`, a visitor row that may not exist yet.
3. Carol later lands on the site with a fresh client id `v-99`; the `_rta_svid` cookie makes
   `visitor.server_visitor_id = "svid-42"`, and `v-99.do_not_resolve` is `False` (a brand-new row).
4. `resolve()` → `_is_email_opted_out(v-99)` queries `VisitorEmail WHERE visitor_id = "v-99"` →
   **empty** → gate passes.
5. Check 1 queries `visitor_id IN ("v-99","svid-42")` → finds `carol@corp.com` →
   `_save_identified(..., "form_capture")`. `is_emailable_identity("form_capture")` → **True**.

**The exact test that would catch it.**
Lane: **integration**. File: `tests/integration/test_optout_flow.py`.
Seed the `VisitorEmail` under the svid, `add_suppression(email, "do_not_process")`, seed a fresh
visitor carrying that `server_visitor_id`, run the real `IdentityResolver.resolve()`, and assert
no `IdentifiedVisitor` row exists for the new visitor. Assert on the row, not the return value —
`resolve()` returning `None` for an unrelated reason would otherwise green a broken gate.

---

## 7. `corroborate_identity` has zero production call sites — `identity_signals` is a write-only PII sink

**Severity: MEDIUM-HIGH — GDPR data-minimisation (encrypted email + IP retained per open/click for no purpose); documented capability does not exist**

**Location:** `apps/api/services/identity_signals.py:157-190`

`grep -rn "corroborate_identity" apps/api/` returns exactly four hits: the definition, its own log
line, and two docstrings (`identity_signals.py:4`, `models/identity_signal.py:15`, `config.py:933`).
**No caller.** The resolver's "confidence-scoring step", which the function's own docstring names as
its sole intended call site, does not import it. Meanwhile `record_signal` *is* wired
(`routers/webhooks.py:24, 96`), so with `identity_signals_enabled = True` the system writes one
`encrypt_pii(email)` + `email_hash(email)` + raw IP row per SendGrid open and click, forever, and
nothing ever reads them.

`process/context/all-context.md` describes this layer as shipped and **VERIFIED 24-07-26**, and
lists `identity_signals_enabled` among the flags awaiting an operator flip — i.e. the flip would
turn on pure PII accumulation with zero product effect.

**Why it is currently untested.** `tests/unit/test_identity_signals.py:134` and `:152` call
`corroborate_identity(...)` directly, and `tests/integration/test_identity_signals_persistence.py:58`
(`test_corroborate_join_by_ip_and_email`) does the same. Direct-call coverage makes the function
look fully exercised while proving nothing about wiring. The file even contains the mirror-image
assertion — `test_module_has_no_identified_visitor_write_import` (`:159`) — proving the *absence*
of an import, but nothing asserting the *presence* of the read.

**Concrete failing scenario.** Not a crash — a permanent no-op. Operator flips
`identity_signals_enabled=true` in production on the strength of the "VERIFIED" context note. Over
a month, N campaign opens/clicks write N `identity_signals` rows containing ciphertext email + IP +
site_id. Every identity resolution during that month produces byte-identical output to
`identity_signals_enabled=false`, because no code path reads the table. The rows are pure retained
PII, and the "corroborating signal source" recorded in the architecture docs does not exist.

**The exact test that would catch it.**
Lane: **unit**. File: `tests/unit/test_identity_signals.py`, directly beside the existing
negative-import test.

```
def test_corroborate_identity_is_actually_wired_into_a_read_path():
    """Mirror of test_module_has_no_identified_visitor_write_import: that one proves
    identity_signals cannot WRITE an identity; this proves something READS its output."""
    hits = [p for p in Path("apps/api").rglob("*.py")
            if p.name != "identity_signals.py"
            and "corroborate_identity" in p.read_text()
            and not p.read_text().count("corroborate_identity") == p.read_text().count("``corroborate_identity``")]
    assert hits, "identity_signals writes PII that no production code path reads"
```
(A plain AST import-scan over `apps/api/` for a non-docstring reference is the robust form.)

---

## 8. A full aggregation recompute silently resurrects a cleared privacy hold

**Severity: MEDIUM — the product's only escape hatch is reverted with no user action and no audit trail**

**Location:** `apps/api/services/visitor_aggregator.py:325` + `:241` / `:757`;
`apps/api/routers/visitors.py:1131-1133`; trigger at `apps/api/tasks/aggregation_tasks.py:19-37`

`clear_privacy_hold` writes exactly one thing — `visitor.do_not_resolve = False` — and records the
act only in a structlog line (`visitors.py:1139-1145`). Nothing durable marks "an owner deliberately
cleared this". The aggregator's full-recompute branch (`build_aggregate_sql(since=None)`, which
emits `WHERE site_id = :site_id` with no window clause) then re-derives the flag from the entire
retained event history:

```sql
BOOL_OR(optout) AS do_not_resolve            -- :325, over ALL events
```
…and merges it with `visitors.do_not_resolve OR EXCLUDED.do_not_resolve` (`:241`, `:757`). Since
the original GPC events are still in `events` (90-day purge), `EXCLUDED.do_not_resolve` is `True`
and the hold comes back. The *incremental* path is safe — its window is `created_at > since`, so
historical opt-out events fall outside and `BOOL_OR` yields `False` — which is why this only bites
on the full path.

**Why it is currently untested.**
`tests/integration/test_privacy_hold_clear.py::test_integration_clear_then_reoptout_resticks`
(line 275) is the closest test and it inserts a **new** opt-out event first, which is documented,
expected behaviour. No test clears a hold and then runs `aggregate_visitors_for_site(...,
since=None)` over unchanged history. `tests/integration/test_aggregation_sweep_full_recompute.py`
(the unit sibling at `tests/unit/test_aggregation_sweep_full_recompute.py`) exercises the recompute
path but not against a cleared hold.

**Concrete failing scenario.**
1. Visitor `v-held` on site `S` has `do_not_resolve = True` from a GPC event at T0.
2. Owner clears it at T1 (endpoint returns `{"cleared": true}`; UI stops showing "Privacy hold").
3. At T2 either `aggregation_incremental_enabled` is off, or `_aggregate_all(full_recompute=True)`
   runs as a repair (`aggregation_tasks.py:27`: "forces the unbounded repair path regardless of
   the [watermark]").
4. `BOOL_OR(optout)` over all of `S`'s events → `True` for `v-held` → upsert `False OR True` →
   `do_not_resolve = True`.
5. The owner's deliberate action is gone; `/resolve` short-circuits with `privacy_opt_out` again;
   nothing in the product explains why. There is no re-clear loop that terminates, since a repair
   can run at any time.

I am flagging this as a **behaviour question the test should pin either way** — the sticky
semantics may be the intended reading. What is not defensible is that neither reading is asserted
anywhere, so a future change to the recompute window would flip it undetected.

**The exact test that would catch it.**
Lane: **integration**. File: `tests/integration/test_privacy_hold_clear.py`.

```
async def test_integration_clear_survives_a_full_recompute(test_client, test_db, hold_setup):
    await test_client.post(f"/api/v1/visitors/{site_id}/v-held/clear-privacy-hold", headers=...)
    await aggregate_visitors_for_site(test_db, site_id, since=None)   # unbounded repair path
    assert await _do_not_resolve(test_db, site_id, "v-held") is False, \
        "full recompute resurrected a deliberately cleared privacy hold"
```
If the team decides resurrection *is* correct, invert the assertion and add the reason — the
current state, where neither is asserted, is the actual gap.

---

## 9. Email-dedup merge can alias a real human onto an agent-origin identity, permanently silencing them

**Severity: MEDIUM — data/revenue loss (a legitimate lead becomes non-contactable) + a human visitor row pointing at a synthetic agent visitor id**

**Location:** `apps/api/services/identity_resolver.py:1165-1189`

```python
existing_by_email = await self.db.execute(
    select(IdentifiedVisitor).where(
        IdentifiedVisitor.site_id == visitor.site_id,
        func.lower(IdentifiedVisitor.email) == data["email"],
        IdentifiedVisitor.visitor_id != visitor.visitor_id,
    )
)
```
No `source_agent_visit_id IS NULL` predicate, no `is_abuse_flagged IS FALSE` predicate, and no
`human_only_visitor_filter()`. Whatever row matches the email becomes the canonical identity for
the new visitor, and `_save_identified` returns it unchanged. The AC10 guard then applies the
agent row's marker to the human.

**Why it is currently untested.** `tests/unit/test_agent_origin_exclusion.py` covers the pure guard
function (C1/C2) and marker atomicity — line 226 asserts on an `IdentifiedVisitor` the test itself
constructs. `tests/unit/test_agent_marker.py` covers marker propagation. `grep -n
"canonical_visitor_id\|merged" tests/unit/test_agent_origin_exclusion.py tests/unit/test_agent_marker.py`
→ **no hits**. The merge branch of `_save_identified` is never exercised with an agent-marked row
present anywhere in the suite.

**Concrete failing scenario.**
1. `run_company_resolution_sweep` processes an `AgentVisit` from a real corporate network on site
   `S`. It creates `Visitor(visitor_id="agent:<uuid>", is_agent_derived=True)` and resolves the IP
   through Hunter → `dana@corp.com`. The row carries `source_agent_visit_id = "<uuid>"` (correct;
   non-emailable by design).
2. Two days later Dana herself visits site `S` as `v-77`, fills in a form with `dana@corp.com`.
3. `_save_identified(v-77, {...}, "form_capture")` → `existing_by_email` matches the **agent row**
   → `v-77.identity_status = "merged"`, `v-77.canonical_visitor_id = "agent:<uuid>"`, and the
   function returns the agent's `IdentifiedVisitor`.
4. `v-77` now has no identity row of its own. Every emailability check resolves through the
   canonical row: `is_emailable_identity("hunter", "<uuid>", False)` → **False**, twice over.
   A first-party form capture — the highest-quality lead the product produces — is permanently
   excluded from campaigns and exports, and the human's visitor row points at a synthetic
   `agent:` id that `human_only_visitor_filter()` is designed to hide.

**The exact test that would catch it.**
Lane: **unit** (with a DB session — `tests/unit/test_agent_origin_exclusion.py` already uses one).

```
async def test_email_dedup_never_merges_a_human_onto_an_agent_row(db):
    # seed IdentifiedVisitor(visitor_id="agent:x", email="dana@corp.com",
    #                        source_agent_visit_id="x", resolution_provider="hunter")
    row = await IdentityResolver(db)._save_identified(
        human_visitor, {"email": "dana@corp.com", "full_name": "Dana"}, "form_capture")
    assert row.source_agent_visit_id is None, "human merged onto an agent-origin identity"
    assert human_visitor.canonical_visitor_id != "agent:x"
    assert is_emailable_identity(row.resolution_provider, row.source_agent_visit_id, False) is True
```
The third assertion is the one that states the business requirement rather than the mechanism.

---

## 10. `record_signal`'s `do_not_resolve` gate misses a visitor whose only email link is `visitor_emails`

**Severity: MEDIUM — privacy gate is narrower than its documented contract; latent behind finding #7**

**Location:** `apps/api/services/identity_signals.py:64-92` (`_visitor_do_not_resolve`)

Gate 4 resolves email → visitor through `IdentifiedVisitor` only:

```python
select(IdentifiedVisitor.site_id, IdentifiedVisitor.visitor_id).where(
    func.lower(IdentifiedVisitor.email) == norm
)
```
Its own docstring says it "inlines the same join used by `suppression._cascade_suppress`". It does
not: `_cascade_suppress` (`suppression.py:75-90`) builds `pairs` from the **union** of
`IdentifiedVisitor` *and* `VisitorEmail`. So a visitor who captured an email but was never
identified — and who carries `do_not_resolve = True` — passes gate 4, and a signal row containing
their encrypted email and IP is written.

**Why it is currently untested.** `tests/unit/test_identity_signals.py::test_rejects_do_not_resolve`
(line 92) and `tests/integration/test_identity_signals_persistence.py::test_identity_signal_skipped_when_do_not_resolve`
(line 75) both seed an `IdentifiedVisitor` to establish the link — the exact shape the query
handles. Neither seeds a `VisitorEmail`-only visitor.

**Concrete failing scenario.** Visitor `v-5` on site `S` submits a form (`VisitorEmail` row for
`erin@corp.com`) but the resolution waterfall never produces an `IdentifiedVisitor` (no-match /
budget exhausted). Erin then sends GPC; `visitors.do_not_resolve = True`. A campaign email from a
prior touch is opened; SendGrid posts `{"event":"open","email":"erin@corp.com","site_id":"S","ip":...}`.
Gates 1-3 pass; gate 4's query returns no rows; `IdentitySignal(email_ciphertext=…, ip=…)` is
committed for a person who has opted out of processing.

Blast radius today is retention-only, because nothing reads `identity_signals` (finding #7). If #7
is fixed by wiring `corroborate_identity` into the confidence step, this becomes a live
opt-out-defeating confidence bump — so the two should be fixed in the same change.

**The exact test that would catch it.**
Lane: **unit**. File: `tests/unit/test_identity_signals.py`, beside `test_rejects_do_not_resolve`.
Seed only `Visitor(do_not_resolve=True)` + `VisitorEmail(email=…)` (no `IdentifiedVisitor`), call
`record_signal`, and assert `select(func.count()).select_from(IdentitySignal)` is `0`.

---

## 11. `record_signal`'s datacenter gate is vacuous in the default configuration, and every test patches over it

**Severity: MEDIUM-LOW — the "4 write gates" contract silently degrades to 3; flag-off/keyless evidence is vacuous**

**Location:** `apps/api/services/company_resolver.py:361-420` (`is_datacenter_ip`) and `:165-176`
(`check_ip_privacy`), consumed at `identity_signals.py:117-122`

Both gate 1 and gate 2 fail open to "not blocked" when unconfigured:

* `is_datacenter_ip`: with no MaxMind DB (`lookup_asn` returns `None`) **and** no `ipinfo_token`,
  it `return False` at `:400` ("no local DB and no token → fail-open").
* `check_ip_privacy`: `if not settings.ipinfo_token: return None` (`:173-174`), and
  `is_proxy_or_vpn(None)` is falsy.

So in any environment without both a MaxMind file and an IPinfo token — which includes
`MOCK_EXTERNAL_APIS=true` dev and the default test config — gates 1 and 2 are unconditional
passes. The module docstring's "Every write passes ALL 4 gates first" is true only under a
configuration nothing asserts.

**Why it is currently untested.** `tests/unit/test_identity_signals.py::test_rejects_datacenter_ip`
(line 65) and `test_rejects_proxy_vpn` (line 73) patch `is_datacenter_ip` / `check_ip_privacy`
directly, so they prove the *branching* and never touch the real fail-open. The happy-path test
(`test_happy_path_stores_encrypted_email`, line 103) runs in the keyless config and passes for the
wrong reason — the gates it is implicitly relying on are inert.

**Concrete failing scenario.** SendGrid's own image-proxy opens (the exact case gate 1 exists to
reject — "SendGrid infra, image-proxy opens", `identity_signals.py:107`) arrive from a datacenter
IP. In a deployment without MaxMind/IPinfo, `is_datacenter_ip` returns `False`, and every proxied
open writes an `IdentitySignal` attributing that datacenter IP to a real person's email. If
`corroborate_identity` is ever wired (finding #7), those rows match by
`IdentitySignal.ip == ip` — with **no `site_id` filter** (`identity_signals.py:169`) — and would
bump confidence for whoever next appears on a shared proxy IP, across tenants.

**The exact test that would catch it.**
Lane: **unit**. File: `tests/unit/test_identity_signals.py`.
Two assertions, neither patching the gate function:
```
async def test_gate1_is_not_vacuous_without_providers(monkeypatch):
    monkeypatch.setattr(settings, "ipinfo_token", "")
    monkeypatch.setattr(asn_lookup, "lookup_asn", lambda ip: (None, None))
    assert await is_datacenter_ip("52.1.2.3") is False      # documents the fail-open explicitly
    # and: record_signal must therefore refuse to run at all, or the gate contract must be relaxed
```
Pair it with a config-level assertion that `identity_signals_enabled` cannot be `True` while both
ASN sources are absent — the enable-time precondition is what actually protects the invariant.

---

## Checked and NOT a gap (negative results, on record)

These were the highest-prior-probability hypotheses given this repo's history of silent no-ops.
All were falsified by reading the code:

* **`ON CONFLICT` arbiter indexes missing from the `create_all` test schema.** All three are
  declared in the models, so `Base.metadata.create_all` builds them and the integration lane is
  faithful here:
  `beam_identity_graph` → `Index("uq_beam_identity_fp_email", "fingerprint", "email", unique=True)`
  (`models/beam_identity.py:24-29`), matching `_upsert_beam_identity`'s
  `index_elements=["fingerprint","email"]`;
  `suppression_list` → `Index("uq_suppression_hash_scope", "email_hash", "scope", unique=True)`
  (`models/suppression.py:36`), matching `_tombstone_stmt`'s `index_elements=["email_hash","scope"]`;
  `company_graph` → `(ip, source)`. This is *not* the `uq_coop_ledger_expire_per_lot` failure mode.
* **`identity_signals` orphaned by site deletion.** `routers/sites.py:345` includes
  `"identity_signals"` in the cascade tuple, and `:366` deletes `beam_identity_graph` rows by
  `source_site_id`. No gap.
* **PII hooks silently skipped on the conflict-upsert path.** `_save_identified`'s conflict branch
  is a deliberate ORM update (`identity_resolver.py:1240-1246`), so
  `pii_encryption_hooks._sync_identity_pii` fires `before_update` and the ciphertext/bidx dual-write
  holds. The comment explaining why a CORE `ON CONFLICT DO UPDATE` was rejected is accurate.
* **`_check_beam_identity_network` returning erased identities.** It calls `_email_suppressed(node.email)`
  (`:1485`) for `do_not_process`, and `enqueue_erasure` writes tombstones under **both** `erased`
  and `do_not_process` (`_TOMBSTONE_SCOPES`, `graph_erasure.py:75`), so an erased person is caught
  by the pre-existing single-scope check. Covered — provided a tombstone exists at all, which is
  exactly what findings #2 and #3 break.
* **`_visitor_do_not_resolve` broken by PII-at-rest.** The plaintext `email` columns are still the
  source of truth (`pii_encryption_hooks.py:6-9`: "Reads still use the plaintext columns"), and the
  read cutover (step 5d) has not shipped. The plaintext joins in `suppression._cascade_suppress`
  and `identity_signals._visitor_do_not_resolve` are live and correct today. Worth re-auditing at
  the moment the read cutover lands — both would become silent no-ops.

## UNVERIFIED / not pursued

* **`lookup_ip_org` / `_write_through_company_graph` calling `await db.rollback()` and
  `await db.commit()` on a shared session** (`ip_org_lookup.py:74`, `:179`;
  `company_resolver.py` write-through). Structurally this can discard a caller's pending
  uncommitted work — e.g. a `ResolutionLog` added but not yet committed, which would silently
  disarm the 30-day retry lock and re-spend provider budget every sweep. I could not establish
  the call order: the enclosing rung is `_resolve_via_local_ip_org` ←
  `resolve_company_cached`, and I did not trace that back to a resolver call site with pending
  session state. Reported as a hazard to trace, not as a defect.
