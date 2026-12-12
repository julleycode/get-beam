# Untested edge cases — AI-agent traffic (EvalLayer), agent gateway/MCP, outbound connectors

Date: 02-09-26
Scope: `apps/api/services/agent_*`, `apps/api/routers/agent_*`, `apps/api/routers/agents.py`,
`apps/api/services/ads/`, `apps/api/services/ads_push.py`, `apps/api/routers/ads.py`,
`apps/api/routers/crm.py`, `apps/api/services/crm_push.py`, `apps/api/tasks/`.
Method: read-only. No tests run, no external calls, no `.env*` reads.

Ranked most-severe first. Findings the sibling hunts already established
(`is_emailable_identity` 5 call sites / 4-file tripwire; `ingest_trust_cf_connecting_ip`
default; `sanitize_profiles` fixed field table) are **not** re-reported — G-03 and G-04
below build on them with consequences specific to this surface.

---

## G-01 — The edge fetch-beacon NULL-clobbers `agent_visits.ip_address`, silently disabling both agent sweeps

**Severity: HIGH.** Blast radius: every site running both the pixel and the H5 edge beacon.
Kills IP verification (`ip-verified` / `ip-mismatch` can never be reached) *and*
agent→company resolution, for every vendor, permanently, with no error anywhere.

**Location**
- `apps/api/services/agent_fetch_beacon.py:102` — `await persist_agent_visit(db, payload.site_id, classification, "", payload.path)` (empty-string IP, by design: "No fetcher IP is available server-side").
- `apps/api/services/agent_visit_persistence.py:143` — the `ON CONFLICT DO UPDATE` `set_` clause contains `"ip_address": ip_address or None`.

**Mechanism.** `persist_agent_visit` upserts on `(site_id, vendor, product_or_ua_token)`
(`agent_visit_persistence.py:138`). The pixel ingest path, the public gateway
(`agent_gateway.py:119`) and the beacon all write the **same rollup row**. The beacon
passes `""`, so `ip_address or None` evaluates to `None` and the `ON CONFLICT` branch
writes `NULL` over whatever real IP the ingest path had stored. It is an unconditional
overwrite, not a `COALESCE` — contrast `build_dedup_key`'s careful preservation reasoning
in the same file, and the deliberate `coalesce` used for `fingerprint_v3` elsewhere in the
repo.

Downstream, both sweeps are gated on that column:
- `agent_verification.run_verification_sweep` → `agent_verification.py:182`: `if not row.ip_address: continue`.
- `agent_company_resolution.run_company_resolution_sweep` → `agent_company_resolution.py:113`: `AgentVisit.ip_address.isnot(None)`.

So one beacon write per vendor/token per site is enough to remove that row from both
sweeps until the next pixel event re-populates it — and beacons fire for index-tier
crawlers that never execute JS, i.e. exactly the traffic the pixel *cannot* re-populate.

**Why it is currently untested.**
- `tests/unit/test_agent_fetch_beacon.py:53-73` — the `_capture_persist` fixture monkeypatches **both** `persist_agent_visit` and `persist_agent_fetch_event`; its `fake_visit(db, site_id, classification, ip_address, path)` accepts `ip_address` and discards it. Every one of the 11 service-level tests asserts only vendor / tier / path / dedup_key / event_time. The `""` argument is never asserted, and the real upsert is never reached.
- `tests/integration/test_agent_fetch_beacon_integration.py` has three tests (`test_on_demand_writes_both_rows`, `test_token_mint_ts_lands_on_created_at`, `test_tripwire_zero_identity_rows`), all writing beacons into an empty table — there is no pre-existing rollup row carrying an IP, so the clobber cannot show.
- `tests/integration/test_agent_verification_sweep.py` (read in full) builds its three `AgentVisit` fixtures by hand with `ip_address=` set (`:33`) and never routes a beacon or a second `persist_agent_visit` call at them.
- `tests/unit/test_agent_visit_persistence.py` contains **only nine tests, all of the pure helper `_append_capped_path`**. `persist_agent_visit` itself — the function holding the `ON CONFLICT` clause — has no unit test at all.

**Concrete failing scenario.**
1. Pixel ingest for `site_x`: `User-Agent: Mozilla/5.0 (compatible; GPTBot/1.0; +https://openai.com/gptbot)` from `20.171.206.5`. Row `(site_x, openai, gptbot)` now has `ip_address='20.171.206.5'`, `verification_method='ua-only'`.
2. Edge beacon POST `/api/v1/agents/fetch-beacon` with the same UA and `path='/pricing'`.
3. Row `(site_x, openai, gptbot)` now has `ip_address = NULL`, `visit_count = 2`.
4. `run_verification_sweep` runs: the row still matches the `ua-only` + token + 7-day filters, so it is selected, then `continue`d at `agent_verification.py:182`. Verdict never written.
5. `run_company_resolution_sweep` runs: the row fails `ip_address.isnot(None)` and is never even selected.

Expected: the row keeps `20.171.206.5` and is upgraded to `ip-verified`.
Actual: `verification_method` stays `ua-only` forever and no lead is ever resolved.

**Exact test that would catch it.** Integration lane, `tests/integration/test_agent_fetch_beacon_integration.py`:

```python
async def test_beacon_does_not_erase_an_existing_rollup_ip(test_db):
    cls = classify_agent("Mozilla/5.0 (compatible; GPTBot/1.0; +https://openai.com/gptbot)")
    await persist_agent_visit(test_db, site_id, cls, "20.171.206.5", "/")
    await record_fetch_beacon(test_db, FetchBeaconIn(site_id=site_id, user_agent="GPTBot/1.0", path="/pricing"))
    row = (await test_db.execute(select(AgentVisit).where(
        AgentVisit.site_id == site_id, AgentVisit.product_or_ua_token == "gptbot"))).scalar_one()
    assert row.visit_count == 2
    assert row.ip_address == "20.171.206.5"   # currently NULL — fails
```

Plus a unit assertion in `tests/unit/test_agent_visit_persistence.py` that the compiled
`ON CONFLICT` `set_` for `ip_address` is a `COALESCE(EXCLUDED.ip_address, agent_visits.ip_address)`-shaped
expression rather than a bare bind param.

---

## G-02 — IP verification is one-shot and sticky, while the IP it verified is overwritten by every later visit

**Severity: HIGH.** Blast radius: the entire `ip-verified` / `ip-mismatch` signal, i.e. the
only forged-UA detector in EvalLayer. A single legitimate agent visit permanently
launders every subsequent spoofed visit under the same vendor/token on that site.

**Location**
- `apps/api/services/agent_verification.py:171-177` — the sweep's `WHERE` clause is `AgentVisit.verification_method == "ua-only"`.
- `apps/api/services/agent_visit_persistence.py:143` — `"ip_address": ip_address or None` in the `ON CONFLICT` `set_`, i.e. last-writer-wins.

**Mechanism.** `agent_visits` is a **rollup**, one row per `(site_id, vendor, product_or_ua_token)`
— many thousands of distinct source IPs collapse into a single `ip_address` column that is
rewritten on every visit. `verification_method`, however, is written once: the sweep only
ever selects rows still at `ua-only`, so as soon as a row reaches `ip-verified` it is
excluded from the query forever. The two facts combine badly in both directions:

- **Sticky pass.** Once one genuine GPTBot visit from a published range flips the row to `ip-verified`, ten million subsequent visits carrying a forged `GPTBot` UA from any IP on earth inherit that label on the Agents dashboard. Nothing re-checks.
- **Sticky mismatch.** The reverse is equally wrong and is the failure mode the module docstring itself worries about (`agent_verification.py:12-19`, stale datasets): a row flipped to `ip-mismatch` during a dataset gap never returns to `ua-only` or `ip-verified` after `agent_ip_range_refresh` fixes the dataset, because `ip-mismatch != "ua-only"`.
- **Race.** Even for a row still at `ua-only`, the verdict describes whichever IP happened to be written last, not the traffic. The sweep window is 7 days / 500 rows (`_SWEEP_WINDOW_DAYS`, `_SWEEP_BATCH_LIMIT`).

**Why it is currently untested.** Both verification test files assert only the
first-transition behaviour:
- `tests/unit/test_agent_verification.py` (read in full, 8 `verify_ip` tests + 1 sweep test): the sweep test hand-builds three `SimpleNamespace` rows, all with `product_or_ua_token`/`ip_address` and **no `verification_method` attribute at all** — the filter is applied by the mocked `db.execute`, so the `== "ua-only"` predicate is never exercised. It asserts `all(c[1] == "ip-verified" for c in calls)`, i.e. the sweep's `ip-mismatch` write path is not covered either.
- `tests/integration/test_agent_verification_sweep.py:40-75`: three fresh rows, one sweep run, three asserts. No second sweep, no IP mutation between sweeps, no already-verified row in the fixture set.

**Concrete failing scenario.**
1. `site_x` gets a genuine `GPTBot/1.0` fetch from `20.171.206.5` (inside OpenAI's published GPTBot range). Sweep → row `(site_x, openai, gptbot)` becomes `ip-verified`.
2. Attacker sends `User-Agent: Mozilla/5.0 (compatible; GPTBot/1.0; +https://openai.com/gptbot)` from `203.0.113.9` (in no published range), 10 000 times.
3. Row: `visit_count = 10001`, `ip_address = '203.0.113.9'`, `verification_method = 'ip-verified'`.
4. Sweep runs: the row does not match `verification_method == "ua-only"` and is never selected.

Expected: the sweep re-evaluates and writes `ip-mismatch`, the thing the module exists to
produce ("what a forged User-Agent looks like", `agent_verification.py:8`).
Actual: `GET /api/v1/agents/{site_id}?verification_method=ip-verified` (`routers/agents.py:106`)
reports 10 001 verified OpenAI visits.

**Exact test that would catch it.** Integration lane, `tests/integration/test_agent_verification_sweep.py`:

```python
async def test_a_verified_row_is_re_evaluated_when_its_ip_moves_out_of_range(test_db, monkeypatch):
    monkeypatch.setattr(settings, "mock_external_apis", True)
    row = _agent(site_id, "openai", "gptbot", "10.99.0.5")
    test_db.add(row); await test_db.commit()
    await run_verification_sweep(test_db)
    assert await _method(row.id) == "ip-verified"
    row.ip_address = "8.8.8.8"; await test_db.commit()     # a later visit overwrote it
    await run_verification_sweep(test_db)
    assert await _method(row.id) == "ip-mismatch"           # currently still "ip-verified"
```

and a unit test that the sweep's `WHERE` compiles with `verification_method IN ('ua-only','ip-mismatch')`
(or drops the predicate and relies on a `last_verified_at` watermark instead).

---

## G-03 — `CF-Connecting-IP` is trusted with no Cloudflare-edge check, so the *caller* picks the IP that verification judges and that resolution turns into a lead

**Severity: HIGH.** Blast radius: forged `ip-verified` badges; attacker-chosen company
attribution on any tenant; identity-resolution budget spent on an attacker-supplied IP.
Builds on the sibling finding that `ingest_trust_cf_connecting_ip` defaults `True` with
`trusted_proxy_hops = 0` and no CF-range validation — the agent-surface consequence is new.

**Location**
- `apps/api/services/ip_resolution.py:55-63` — `if _cf_settings.ingest_trust_cf_connecting_ip: cf_ip = request.headers.get("cf-connecting-ip")`; the only validation is `ipaddress.ip_address(cf_ip)`. There is no check that `request.client.host` is a Cloudflare edge address, and the CF branch runs **before** the `hops <= 0` "trust nothing" guard at `:81`.
- Consumers on this surface: `apps/api/services/agent_gateway.py:118` (`record_gateway_visit`, public + unauthenticated) and the ingest path (`routers/events.py`, `ip_address = resolve_client_ip(request)`).
- `apps/api/services/agent_verification.py:184` — `verify_ip(row.product_or_ua_token, row.ip_address)` judges exactly that stored value.

**Mechanism.** `resolve_client_ip` returns any syntactically valid `CF-Connecting-IP` the
caller sends. Through Cloudflare the header is overwritten by the edge and this is safe;
**direct to the origin it is not**, and nothing in the resolver knows which case it is in.
The stored `agent_visits.ip_address` is therefore attacker-chosen whenever the origin is
reachable without traversing CF. Two distinct payoffs on this surface:

1. **Forged verification.** Pair `CF-Connecting-IP: <an IP inside OpenAI's published GPTBot range>` with `User-Agent: GPTBot/1.0`. The sweep's `verify_ip` returns `ip-verified` — the confidence upgrade that is supposed to be the *defence against* UA forgery is granted on a header the forger controls. Combined with G-02, the label is then permanent.
2. **Company/lead poisoning on an arbitrary tenant.** `run_company_resolution_sweep` (`agent_company_resolution.py:110-151`) has **no verification gate** by design ("resolve()'s own IP-quality gates are the correct and sufficient filter"). It takes the stored IP, builds a synthetic `Visitor`, runs the full paid waterfall, and on a hit calls `_upsert_company` and sets `resolved_company_id`. Feed it a target corporation's public IP and the victim site's dashboard gains a `Company` row and an `IdentifiedVisitor` for a company that never visited. The AC10 marker keeps that row non-emailable — the guardrail holds — but the *data* is fabricated and the site's 50/day identity budget is spent producing it.

**Why it is currently untested.**
- `tests/unit/test_ip_resolution.py` has exactly three CF tests — `test_cf_connecting_ip_used_when_flag_on` (`:97`), `test_cf_connecting_ip_ignored_when_flag_off` (`:108`), `test_cf_connecting_ip_falls_back_on_malformed_value` (`:117`). All three vary the **flag** or the **header syntax**; none varies the **peer**. There is no test asserting that a `CF-Connecting-IP` arriving from a non-Cloudflare `request.client.host` is ignored — because there is no code to ignore it.
- `tests/unit/test_agent_verification.py` calls `verify_ip` with literal strings; it never originates an IP from a request, so the trust boundary is invisible to it.
- `tests/unit/test_agent_company_resolution.py` builds `AgentVisit` fixtures with hardcoded IPs; nothing asserts provenance.
- Nothing anywhere asserts that `record_gateway_visit`'s stored IP came from a trusted hop.

**Concrete failing scenario.** With `agent_gateway_enabled = True` and a site profile
enabled (no authentication of any kind required):

```
POST /api/v1/agent/site_victim/mcp
User-Agent: Mozilla/5.0 (compatible; ChatGPT-User/1.0; +https://openai.com/bot)
CF-Connecting-IP: 20.171.206.5
Content-Type: application/json

{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"get_pricing"}}
```

→ `record_gateway_visit` stores `(site_victim, openai, chatgpt-user, ip_address='20.171.206.5')`.
Next sweep: `verification_method = 'ip-verified'`. Swap the header for a target company's
office IP and the same request produces a fabricated `Company` + `IdentifiedVisitor` on
`site_victim`.

**Exact test that would catch it.** Unit lane, `tests/unit/test_ip_resolution.py`:

```python
def test_cf_connecting_ip_is_ignored_when_the_peer_is_not_a_cloudflare_edge(monkeypatch):
    monkeypatch.setattr(settings, "ingest_trust_cf_connecting_ip", True)
    req = _request(client_host="203.0.113.7", headers={"cf-connecting-ip": "20.171.206.5"})
    assert resolve_client_ip(req) == "203.0.113.7"     # currently returns 20.171.206.5
```

plus an integration test that a gateway request carrying a forged `CF-Connecting-IP`
from a non-CF peer does not produce an `ip-verified` row after `run_verification_sweep`.

---

## G-04 — The public gateway writes the agent tables with no `agent_detection_enabled` gate, no dedup key, and a caller-controlled vendor

**Severity: MEDIUM-HIGH.** Blast radius: unbounded unauthenticated writes to
`agent_fetch_events`; fabricated vendor attribution on the Agents dashboard; flag-coupling
surprise (detection tables fill while the detection flag reads OFF).

**Location**
- `apps/api/services/agent_gateway.py:113-122` — `record_gateway_visit` checks **only** `classify_agent(...) is not None`. There is no `settings.agent_detection_enabled` check; the only gate upstream is `agent_gateway_enabled` + `AgentProfile.enabled` (`resolve_public_profile`, `:142-159`).
- `apps/api/services/agent_gateway.py:120-122` — `persist_agent_fetch_event(db, site_id, classification, tier, ip_address, surface)` is called with **no `dedup_key`**, so `build_dedup_key`'s replay suppression never applies (`agent_visit_persistence.py:79-80`: a `None` key inserts unconditionally, and the partial unique index cannot collide).
- Called from four unauthenticated routes: `routers/agent_gateway.py:75, 92, 137` and `routers/agent_mcp.py:169, 181, 188`.

**Mechanism.** The vendor written to `agent_visits.vendor` / `agent_fetch_events.vendor`
is derived purely from the caller's own `User-Agent`. On the ingest path that is at least
tied to a site's real traffic; here it is a public endpoint anyone can call 60×/minute per
route (`PUBLIC_READ_LIMIT`, `MCP_RATE_LIMIT`), each call inserting a fresh append-only
`agent_fetch_events` row because no dedup key is supplied. With four routes the effective
budget is ~240 rows/minute/site/IP, and the rate limiter itself keys on
`resolve_client_ip`, which G-03 shows the caller controls via `CF-Connecting-IP` — so the
per-IP budget is bypassable too.

Separately, the flag coupling is a genuine operator trap: `GET /agents/{site_id}/stats`
returns `detection_enabled: settings.agent_detection_enabled` (`routers/agents.py:157`) and
the dashboard branches its empty state on it, while the gateway has been populating the very
tables that endpoint reads.

**Why it is currently untested.**
- `tests/unit/test_agent_mcp.py:459-478` — the `captured_visits` fixture monkeypatches **both** `persist_agent_visit` and `persist_agent_fetch_event`, so no test ever reaches the real write. The three recording tests (`:481`, `:507`, `:522`) assert only *which* labels would be recorded.
- `tests/unit/test_agent_gateway_public.py:290, 363` likewise replaces `record_gateway_visit` wholesale with `fake_record` / `no_visit`.
- `tests/unit/test_agent_stats_flag.py:58` flips `agent_detection_enabled` on the **router** only; nothing asserts the gateway honours it.
- Consequently there is **no test at any tier** in which the public gateway performs a real database write. Grep confirms `record_gateway_visit` appears in exactly two test files, both patching it out.

**Concrete failing scenario.** `agent_gateway_enabled = True`, `AgentProfile.enabled = True`,
`agent_detection_enabled = False` (the shipped default):

```
GET /api/v1/agent/site_x/manifest.json
User-Agent: Mozilla/5.0 (compatible; PerplexityBot/1.0; +https://perplexity.ai/perplexitybot)
```

repeated 60×. Result: `agent_visits` gains a `(site_x, perplexity, perplexitybot)` row with
`visit_count = 60`, and `agent_fetch_events` gains 60 rows — while
`GET /api/v1/agents/site_x/stats` reports `detection_enabled: false`. The site owner sees
60 Perplexity visits from a vendor that never called.

**Exact test that would catch it.** Unit lane, `tests/unit/test_agent_gateway_public.py`,
using the real persistence functions against a `FakeSession` that records `execute`/`commit`:

```python
async def test_gateway_records_nothing_while_agent_detection_is_off(gateway_on, monkeypatch):
    monkeypatch.setattr(gw_settings, "agent_detection_enabled", False)
    ... GET manifest.json with a PerplexityBot UA ...
    assert captured_writes == []          # currently two writes are issued
```

plus, integration lane, an assertion that two identical gateway fetches produce **one**
`agent_fetch_events` row (i.e. the gateway supplies a `dedup_key` derived from something
retry-stable) rather than two.

---

## G-05 — A push that creates a platform audience and then fails to upload orphans it; the retry creates a duplicate, defeating AC6

**Severity: MEDIUM-HIGH.** Blast radius: both live ad connectors (Meta + Google). Leaves
partially-populated audiences in the customer's ad account that Beam can never reference
again, and grows a new one on every retry.

**Location**
- `apps/api/services/ads_push.py:285-309` — `create_or_update_audience` is called inside `try:`; on any exception the handler returns `PushSegmentOutcome(failed=len(contacts))` and **never reaches** the `AdAudienceLink` upsert at `:315-334`.
- `apps/api/services/ads/meta.py:326-362` — `_post(.../customaudiences)` creates the audience and returns its id, **then** `_post(.../{audience_id}/users)` uploads. A failure in the second call discards `audience_id`, which exists only as a local variable.
- `apps/api/services/ads/google.py:346-359` + `:390-450` — identical shape: `_create_user_list` mutates a real `UserList`, then `_ingest_members` batches at 10 000. A failure on batch *n* discards the resource name, and `_create_user_list` names each list `f"Beam segment {site_id} {uuid.uuid4().hex[:8]}"`, so the duplicate is not even name-deduplicated on Google's side.

**Mechanism.** `platform_audience_id` is persisted only on the fully-successful path. Both
providers perform a **create** followed by a **separate, retried, network-bound upload**;
`_http_retry` gives up after 3 attempts and re-raises (`reraise=True`,
`meta.py:91-96` / `google.py`), which lands in `ads_push.py:301`'s generic
`except Exception`. The comment at `meta.py:322-323` states the intended contract
explicitly — "a repeat push reuses the stored id instead of creating a duplicate (AC6)" —
and that contract is exactly what this path breaks. Google additionally strands the
already-ingested batches: batch 1's 10 000 hashed emails sit in a `UserList` whose resource
name no longer exists anywhere in Beam.

**Why it is currently untested.** Reading the full test-name inventory:
- `tests/unit/test_ads_meta.py` — `test_first_push_creates_audience_then_uploads` (`:195`) and `test_repeat_push_reuses_the_link_audience_id_and_skips_creation` (`:220`) both stub a *successful* `_post`. `test_invalid_entries_are_reported_as_failed` (`:263`) exercises `num_invalid_entries` on a **successful** ack, not an exception. `test_tos_error_raises_the_dedicated_exception_not_a_generic_failure` (`:322`) raises on the create, before any audience exists.
- `tests/unit/test_ads_google.py` — same shape: `:197` create-then-ingest happy path, `:240` reuse path, `:265` payload shape, `:293` empty list. No test where `_create_user_list` succeeds and `_ingest_members` raises.
- `tests/integration/test_ads_upsert.py:65, 101` — the only reuse-vs-duplicate assertions, and they run in **mock mode**, where `create_or_update_audience` short-circuits at `meta.py:310` / `google.py:334` and never touches the two-call sequence at all. Mock-mode reuse proves nothing about the live path.

So the one behaviour AC6 names is verified only where the code under test is bypassed.

**Concrete failing scenario.** Meta, live mode, segment of 5 000 contacts, no prior
`AdAudienceLink`:
1. `POST /api/v1/ads/{site_id}/connections/meta/push`.
2. `_post(.../act_123/customaudiences)` → `{"id": "6123456789"}`. Audience created in the customer's account.
3. `_post(.../6123456789/users)` → HTTP 503 three times (`_TRANSIENT_HTTP_STATUSES`), `_http_retry` re-raises `httpx.HTTPStatusError`.
4. `ads_push.py:301` → `PushSegmentOutcome(found=True, failed=5000, ...)`. No `AdAudienceLink` row.
5. User clicks Push again → `link` is still `None` → `_post(.../customaudiences)` creates audience `6123456790`.

Expected: audience `6123456789` is persisted on creation and reused.
Actual: one empty orphan audience per failed attempt, forever.

**Exact test that would catch it.** Unit lane, `tests/unit/test_ads_meta.py` (and the twin
in `test_ads_google.py`):

```python
async def test_audience_id_survives_an_upload_failure(real_mode, monkeypatch, ...):
    calls = []
    async def fake_post(self, url, data, account_hint=""):
        calls.append(url)
        if url.endswith("/customaudiences"):
            return {"id": "6123456789"}
        raise httpx.HTTPStatusError("boom", request=..., response=_resp(503))
    monkeypatch.setattr(MetaAdsProvider, "_post", fake_post)
    out = await push_segment_to_ads(db, site_id, "meta", segment_id)
    link = await _get_link(db, conn.id, segment_id)
    assert link is not None and link.platform_audience_id == "6123456789"  # currently None
    assert out.failed == len(contacts)
```

---

## G-06 — The ads Celery task re-enters the dispatch branch and re-enqueues itself: an async ad push never happens

**Severity: HIGH** (once `ads_async_push` is enabled). Blast radius: every ad-audience push
above the async threshold, on both live providers. The push silently never runs, and the
broker fills with a self-replicating task. The existing test suite **encodes** the bug.

**Location**
- `apps/api/tasks/ads_tasks.py:27-30` — `_run` imports and awaits `ads_push.push_segment_to_ads(db, site_id, provider, segment_id)`.
- `apps/api/services/ads_push.py:250-268` — that same function contains the dispatch branch: `if _async_requested and settings.celery_worker_enabled: push_segment_to_ads_task.delay(site_id, provider, segment_id); return PushSegmentOutcome(found=True, queued=True)`.

**Mechanism.** The CRM twin puts the async decision in the **router**
(`routers/crm.py:299-324`) and has the task call the branch-free service
(`crm_tasks.py:27` → `crm_push.push_segment`). The ads code moved the identical branch
*down into the shared service* — and then had the task call that service. So:

`router → push_segment_to_ads → .delay() → worker → _run → push_segment_to_ads → .delay() → …`

`_async_requested` is recomputed from `settings.ads_async_push` and the same
`member_count` for the same `segment_id`, so it is still `True` inside the worker, and
`celery_worker_enabled` is by definition `True` on the worker (both are process-wide env
settings shared between API and worker on a single-env deploy). The recursion has no
depth counter and no `queued` sentinel in the call signature to break it. Every hop
returns `queued=True`, which reads like success in the logs (`ads_async_push_done` at
`ads_tasks.py:31` logs `pushed=0, found=True`), so the failure is invisible.

`ads_tasks.py:5` claims "Mirrors tasks/crm_tasks.py" — it does not; that is the whole bug.

**Why it is currently untested.** `tests/unit/test_celery_worker_gate.py` (read in full)
tests the truth table by calling **the service directly**:

```python
async def _call_ads(member_count: int):                    # :168
    return await ads_push.push_segment_to_ads(_FakeDb(member_count), "site_a", "meta", "seg_1")

async def test_ads_worker_enabled_delays_and_skips_inline(monkeypatch, ads_env):   # :184
    ...
    assert outcome.queued is True
    assert ads_env.calls == [(("site_a", "meta", "seg_1"), {})]
```

That is byte-for-byte the call `ads_tasks._run` makes, and the test asserts it enqueues
rather than pushing. The CRM equivalents call `crm_router.push_segment_endpoint` (`:86`),
which is the correct layer. **No test in the repo ever invokes `ads_tasks._run` or
`crm_tasks._run`** — grep for `push_segment_to_ads` returns only router, service, and
direct-service test call sites. The asymmetry is therefore invisible to the suite.

**Concrete failing scenario.** `ad_audiences_enabled=True`, `ads_async_push=True`,
`celery_worker_enabled=True`, `ads_async_push_threshold=200`, a segment with 500 members:
1. `POST /api/v1/ads/site_a/connections/meta/push` → `ads.py:257` → `push_segment_to_ads`.
2. `_async_requested = True`, worker enabled → `.delay("site_a","meta","seg_1")`, HTTP 200 `{"queued": true}`.
3. Worker picks it up → `_run` → `push_segment_to_ads` → `_async_requested` still `True` → `.delay(...)` again → logs `ads_async_push_done pushed=0`.
4. Repeat forever. `_get_segment_visitors` is never called. Nothing reaches Meta.

Expected: the worker performs the real push (`_get_segment_visitors` → `build_hashed_contacts`
→ `create_or_update_audience` → `AdAudienceLink` upsert).
Actual: zero contacts pushed, ever; one queued task per broker round-trip.

**Exact test that would catch it.** Unit lane, `tests/unit/test_celery_worker_gate.py`:

```python
async def test_the_ads_task_body_performs_the_push_and_never_re_enqueues(monkeypatch, ads_env):
    monkeypatch.setattr(settings, "ads_async_push", True)
    monkeypatch.setattr(settings, "celery_worker_enabled", True)
    monkeypatch.setattr(ads_tasks, "async_session", _fake_session_cm(_FakeDb(500)))
    with pytest.raises(_InlineReached):          # the inline push must run
        await ads_tasks._run("site_a", "meta", "seg_1")
    assert ads_env.calls == []                   # currently: one self-enqueue, no push
```

The structural fix mirrors CRM: move the dispatch branch out of `push_segment_to_ads`
into `routers/ads.py`, or give the service an `allow_async: bool = True` parameter that
`_run` passes as `False`.

---

## G-07 — An oversized `page_path` is stored by the rollup and silently dropped by the fetch-event row: the two agent tables diverge deterministically

**Severity: MEDIUM-HIGH.** Blast radius: silent, permanent loss of `agent_fetch_events`
rows — which is the table the handoff sweep, the link marker, and the analytics
denominator all read. Also an unbounded-growth path on `agent_visits.page_paths`.

**Location**
- `apps/api/schemas/events.py:38` — `page_path: str | None = None`, **no `max_length`** (contrast `event_id` `max_length=64`, `source` `max_length=20`, `goal` `max_length=100` in the same model).
- `apps/api/models/agent_fetch_event.py:73` — `page_path: Mapped[str | None] = mapped_column(String(500), nullable=True)`.
- `apps/api/models/agent_visit.py:39` — `page_paths: Mapped[list[str]] = mapped_column(JSONB, ...)`, capped at 50 *entries* by `_append_capped_path(..., cap=50)` but with **no per-entry length bound**.
- `apps/api/routers/events.py:307` — `agent_path = first_agent_event.page_path`, passed to both writes.
- `apps/api/services/agent_visit_persistence.py:228-238` — the fetch-event insert's fail-open `except Exception` swallows the truncation error and returns `None`.

**Mechanism.** The two agent writes in the ingest agent branch have **different tolerances
for the same input**. A `page_path` over 500 characters:
- lands fine in `agent_visits.page_paths` (JSONB, unconstrained), so `visit_count` increments and the rollup row grows;
- raises `StringDataRightTruncation` on the `agent_fetch_events` insert, which the fail-open handler logs as `agent_fetch_event_persist_failed` and swallows.

Result: the append-only table permanently misses rows that the rollup counted. Everything
downstream of `agent_fetch_events` — `run_handoff_correlation_sweep`'s candidate query
(`agent_handoff_correlation.py:227-236`), the `link_marker` join, and
`fetch_handoff_denominator` — sees a fetch that, per the dashboard, happened. And because
the same `page_path` is what `build_dedup_key` hashes, the failure repeats identically on
every retry.

Separately, `AgentDetailOut.page_paths: list[str]` (`schemas/agents.py:26`) returns the
whole JSONB array on `GET /api/v1/agents/{site_id}/{agent_visit_id}`. With the ingest body
cap at `ingest_body_max_bytes = 262_144` and 50 slots, the row can reach several MB and is
returned verbatim to the dashboard.

**Why it is currently untested.** `tests/unit/test_agent_visit_persistence.py` has nine
tests, all of the pure `_append_capped_path` helper — cap behaviour, dedupe, ordering — and
none of them concerns string length or the DB round-trip. `tests/unit/test_agent_fetch_events.py`
and `tests/integration/test_events_ingest.py` use short literal paths (`"/"`, `"/pricing"`).
No test at any tier sends a `page_path` near the 500-char column bound, and the unit lane
could not catch it anyway (no real Postgres) — this needs the integration lane specifically.

**Concrete failing scenario.** With `agent_detection_enabled=True`:

```
POST /api/v1/events/ingest
User-Agent: Mozilla/5.0 (compatible; GPTBot/1.0; +https://openai.com/gptbot)
{"site_id":"site_x","visitor_id":"v1","events":[
  {"type":"pageview","ts":"2026-09-02T00:00:00Z","event_id":"e1",
   "page_path":"/p?q=AAAA…"   ← 600 characters
}]}
```

Response: 204 (fail-open). `agent_visits` row: `visit_count = 1`, `page_paths` holds the
600-char string. `agent_fetch_events`: **zero rows**, one `agent_fetch_event_persist_failed`
warning. The Agents dashboard shows one GPTBot visit; the handoff denominator shows zero
on-demand fetches.

**Exact test that would catch it.** Integration lane,
`tests/integration/test_agent_fetch_events.py` (or `test_events_ingest.py`):

```python
async def test_an_over_length_page_path_still_writes_both_agent_rows(test_client, test_db, site):
    long_path = "/p?q=" + "A" * 600
    await test_client.post("/api/v1/events/ingest", json=_batch(page_path=long_path),
                           headers={"user-agent": GPTBOT_UA})
    assert (await test_db.scalar(select(func.count()).select_from(AgentVisit))) == 1
    assert (await test_db.scalar(select(func.count()).select_from(AgentFetchEvent))) == 1  # currently 0
```

plus a unit assertion that `schemas/events.py:Event.page_path` carries
`Field(None, max_length=500)`, matching the narrowest column that consumes it.

---

## G-08 — A CDN-cached page mints one stale beacon token, which back-dates `created_at` out of the handoff sweep's lookback: the handoff signal silently yields zero

**Severity: MEDIUM-HIGH.** Blast radius: the headline "human behind the agent" feature.
Produces exactly zero links with no error, on precisely the setup the design assumes
(an edge-cached marketing page). A second, adversarial variant fabricates a link to a
named `visitor_id`.

**Location**
- `apps/api/services/agent_fetch_beacon.py:41-63` — `decode_token_mint_ts` validates only the `"p"` prefix, base36 alphabet, `secs > 0`, and `fromtimestamp` not overflowing. **No plausibility bound** (no "within the last N minutes", no future check).
- `apps/api/services/agent_visit_persistence.py:212-213` — `if event_time is not None: values["created_at"] = event_time`, overriding the `server_default=func.now()`.
- `apps/api/services/agent_handoff_correlation.py:76` — `_UNLINKED_LOOKBACK_MINUTES = 180`; `:229-235` the sweep filters `AgentFetchEvent.created_at > cutoff` and `<= window_closed`, and `:255-262` scans `Event.created_at` in `[fetch_at, fetch_at + 1800s]`.

**Mechanism.** The token *is* the mint time of the **page render**, not of the fetch — the
module says so itself (`agent_fetch_beacon.py:105-107`: "a cached render serves one token
to every fetcher that receives it"). That fact is used to justify folding the vendor into
the dedup key, but its effect on `created_at` is not addressed. On a page served from an
edge cache with any meaningful TTL, every beacon writes `created_at = <render time>`, which
can be minutes or hours old:

- render age **> 180 min** → the fetch never satisfies `created_at > cutoff`, so it is never selected by the sweep. It is not "correlated and found nothing"; it is never examined. Zero links, forever, no log line distinguishing it (`agent_handoff_correlation_sweep_done` reports `processed=0`, which also means "no traffic").
- render age **between 30 and 180 min** → the fetch *is* swept, but its 30-minute candidate window `[fetch_at, fetch_at+1800]` sits entirely in the past, so it scores against clicks that happened before the agent's fetch. `~link_exists` then makes that wrong verdict permanent (`:236`, and the comment at `:246-252` explains why a link is written at most once).

Adversarially, since the beacon secret is a **single global value**
(`settings.beam_fetch_beacon_secret`, `routers/agents.py:51`) and `site_id` is caller-chosen
and only existence-checked (`agent_fetch_beacon.py:92-96`), anyone holding it can post a
beacon for **any tenant** with a hand-minted token placing `created_at` on top of a chosen
victim's click, producing a fabricated `high`-confidence handoff link naming that
`visitor_id`.

**Why it is currently untested.** `tests/unit/test_agent_fetch_beacon.py:197`
(`test_decode_token_mint_ts_edge_cases`) checks six malformed inputs and one valid one —
and the valid one is `_mint_token(1_700_000_000)` = **2023-11-14**, roughly 2.8 years before
the repo's current date, asserted to decode successfully. The suite therefore *positively
asserts* that an arbitrarily stale mint time is accepted. `test_token_mint_ts` (`:168`) and
`test_persist_event_time_sets_created_at` (`:270`) likewise use that same 2023 timestamp.
`tests/unit/test_handoff_correlation.py` and `tests/integration/test_handoff_correlation_integration.py`
construct `AgentFetchEvent` rows with fresh `created_at` values, so the interaction between
a beacon-supplied `created_at` and `_UNLINKED_LOOKBACK_MINUTES` is exercised nowhere.

**Concrete failing scenario.** `agent_fetch_beacon_enabled=True`, page cached at the edge
for 1 hour (well within the `s-maxage=3600` posture the gateway itself uses,
`agent_gateway.py:57`):
1. 12:00 — edge renders `/pricing-overview/{token}` with `token = "p" + base36(unix(12:00))`.
2. 15:30 — ChatGPT-User fetches the cached page; the edge posts the beacon with that same 3.5-hour-old token.
3. `persist_agent_fetch_event` writes `created_at = 12:00`.
4. 15:40 sweep: `cutoff = 12:40`, so `created_at (12:00) > cutoff` is **false**. Row skipped.
5. The human clicks through at 15:35 and is never linked. `handoff_links_count` stays 0.

**Exact test that would catch it.** Unit lane, `tests/unit/test_agent_fetch_beacon.py`:

```python
@pytest.mark.parametrize("age_seconds", [4 * 3600, -600])   # stale render, and future skew
def test_an_implausible_mint_time_is_rejected_and_falls_back_to_receive_time(age_seconds):
    tok = _mint_token(int(datetime.now(timezone.utc).timestamp()) - age_seconds)
    assert decode_token_mint_ts(tok) is None      # currently returns the stale/future datetime
```

plus, integration lane, `tests/integration/test_handoff_correlation_integration.py`:

```python
async def test_a_beacon_with_a_stale_cached_token_is_still_correlated(test_db, ...):
    # beacon carrying a 3h-old mint token, human click 5 min after the *beacon*
    assert (await run_handoff_correlation_sweep(test_db))["linked"] == 1   # currently 0
```

---

## G-09 — The classifier's URL-stripping guard is bypassed by a scheme-less or protocol-relative URL

**Severity: MEDIUM.** Blast radius: any UA can claim any allowlisted vendor from inside a
comment URL — the exact attack the guard was written to stop. Poisons the vendor rollup and
the GEO/AEO analytics, and (with `agent_detection_enabled` on) makes the ingest path
*hard-return 204*, silently discarding every real event in that batch.

**Location** `apps/api/services/agent_classifier.py:92` —
`_URL_RE = re.compile(r"\w+://\S*")`, applied by `_strip_urls` at `:101-103` and used in
`classify_agent` at `:137`.

**Mechanism.** The guard's stated purpose (`:86-91`) is that "any UA whose comment URL
merely mentions a vendor … would be classified as that vendor". But the pattern requires a
literal `<word>://`. Two extremely common URL spellings do not match it:

- **protocol-relative** — `//openai.com/gptbot`
- **scheme-less / bare host** — `www.openai.com/gptbot`, `openai.com/gptbot`

Neither is stripped, so `_contains_token` runs against the full string. The token boundary
class is `[A-Za-z0-9._-]` (`:98`), and both `/` and `)` are outside it, so `gptbot` in
`//openai.com/gptbot)` matches as a whole token and classifies.

**Why it is currently untested.** `tests/unit/test_agent_classifier.py:64-75`
(`test_vendor_name_inside_a_comment_url_does_not_classify`) is parametrized with exactly two
inputs, and **both carry an explicit scheme**:
`"MyScanner/1.0 (+http://example.com/gptbot-detector)"` and
`"SiteAudit/2.1 (+https://audit.example/docs/claudebot)"`. The companion
`test_token_fragment_does_not_classify` (`:79`) covers `-`-joined fragments, not URL forms.
The whole file is 8 tests; there is no scheme-less case anywhere in it.

**Concrete failing scenario.** Literal UA strings:

```
MyScanner/1.0 (+//openai.com/gptbot)          → classifies as openai / gptbot   (expected: None)
SiteAudit/2.1 (+www.anthropic.com/claudebot)  → classifies as anthropic/claudebot (expected: None)
Uptime/3.0 (see openai.com/chatgpt-user)      → classifies as openai / chatgpt-user, tier "on-demand"
```

The third is the worst: it reaches `_ON_DEMAND_TOKENS`, so a generic monitoring bot is fed
into `run_handoff_correlation_sweep` as a live human-behind-the-agent signal.

**Exact test that would catch it.** Unit lane, extend
`tests/unit/test_agent_classifier.py::TestTokenMatchingIsPreciseAndStable`:

```python
@pytest.mark.parametrize("ua", [
    "MyScanner/1.0 (+//openai.com/gptbot)",
    "SiteAudit/2.1 (+www.anthropic.com/claudebot)",
    "Uptime/3.0 (see openai.com/chatgpt-user)",
])
def test_a_scheme_less_comment_url_does_not_classify(ua):
    assert classify_agent(ua) is None      # currently all three classify
```

Fix direction: widen `_URL_RE` to `(?:\w+:)?//\S*|\b(?:www\.)?[\w-]+\.[a-z]{2,}/\S*`, or —
more robustly — require the token to be followed by `/<version>` or a delimiter that a
product token uses and a path segment does not.

---

## G-10 — The MCP body-size cap buffers the entire body before measuring it, so a chunked request is never actually capped

**Severity: MEDIUM.** Blast radius: memory exhaustion on a public, unauthenticated,
body-accepting route. This is the exact defect the repo already solved once for `/ingest`
and did not carry over.

**Location**
- `apps/api/routers/agent_mcp.py:141-143` — `raw = await request.body()` **then** `if len(raw) > MAX_MCP_BODY_BYTES: raise HTTPException(413, ...)`.
- `apps/api/main.py:287` — `IngestBodySizeLimitMiddleware._GUARDED_PATHS = {"/api/v1/events/ingest"}`, so the streaming counter that *does* handle this correctly never sees `/api/v1/agent/{site_id}/mcp`.

**Mechanism.** The module docstring (`agent_mcp.py:15-16`) claims the cap is "enforced from
Content-Length AND from the actual read bytes, BEFORE any JSON parsing, so a forged/absent
header cannot get a multi-megabyte blob into the parser." That is true of the **parser** and
false of **memory**: `await request.body()` reads and concatenates every `http.request`
message before returning, so a `Transfer-Encoding: chunked` request (or one with an
understated `Content-Length` — the `except ValueError: pass` at `:137-139` explicitly falls
through) is fully materialised in the worker process and only then rejected with 413.

`IngestBodySizeLimitMiddleware` (`main.py:268-345`) implements precisely the correct shape —
a Content-Length fast path plus "a running byte count across every `http.request` message —
the only guard that holds for chunked transfer-encoding". Its `_GUARDED_PATHS` set is a
single hard-coded literal and was never extended when the MCP route landed.

**Why it is currently untested.** `tests/unit/test_agent_mcp.py:333` posts an oversized
`blob` with a normal `content-type` header and asserts 413 — but `httpx`/`ASGITransport`
sets `Content-Length` automatically, so that test exercises only the **header** fast path at
`:131-135`. `:351` posts a *forged short* `content-length: 12` and asserts the actual-bytes
check catches it — which it does, **after buffering**. There is no chunked-encoding test, and
no test asserts that the bytes were never accumulated. `tests/unit/test_pixel.py` /
`test_events_ingest.py` cover the streaming middleware only for `/ingest`.

**Concrete failing scenario.**

```
POST /api/v1/agent/site_x/mcp
Transfer-Encoding: chunked
(no Content-Length)
<200 MB streamed in 8 KB chunks>
```

`declared is None` → the fast path is skipped entirely. `await request.body()` accumulates
all 200 MB in the process, then `len(raw) > 16384` → 413. Repeat concurrently to exhaust the
container. Note this happens **after** `resolve_public_profile` (`:125`), so it costs a DB
round-trip per attempt too, and the slowapi budget is only 60/min *per resolved IP* — which
G-03 shows the caller chooses.

**Exact test that would catch it.** Unit lane, `tests/unit/test_agent_mcp.py`, driving the
ASGI app directly so the receive channel can be controlled:

```python
async def test_a_chunked_oversized_body_is_rejected_without_being_buffered():
    consumed = 0
    async def receive():
        nonlocal consumed
        consumed += 8192
        return {"type": "http.request", "body": b"x" * 8192, "more_body": True}
    ... drive app(scope_without_content_length, receive, send) ...
    assert status == 413
    assert consumed <= MAX_MCP_BODY_BYTES + 8192      # currently unbounded
```

Fix direction: add `/api/v1/agent/{site_id}/mcp` to the middleware (it matches on exact
paths, so it needs a prefix/regex form), or replicate the counting `receive()` in the route.

---

## G-11 — The EEA fail-closed exclusion guards the Google *API* push but not the Google *CSV* export, which lands in the same Customer Match list

**Severity: MEDIUM.** Blast radius: EEA visitors' hashed emails reaching Google Customer
Match without the consent determination the API path refuses to make — via a door the
owner is actively pointed at when the API connector is unavailable.

**Location**
- `apps/api/services/ads_push.py:275-276` — `if provider == "google": rows = exclude_eea_rows(rows)`.
- `apps/api/services/csv_exporter.py:163-176` — `export_google_csv` calls `_get_segment_visitors(...)` and writes `Email, Phone, First Name, Last Name, Country, Zip` with **no EEA filter**.
- `apps/api/services/ads/linkedin.py:7-8` — the stub explicitly directs users to "the LinkedIn CSV export path (services/csv_exporter.py) … the supported LinkedIn workflow", establishing CSV as a first-class, actively-recommended egress.

**Mechanism.** `exclude_eea_rows` is documented as implementing SPEC OQ4 decision (c), a
*blanket* EEA exclusion, fail-closed even on unknown country, because "Beam has no
per-visitor consent record today" (`ads_push.py:44-52`). That reasoning is about the
**destination** (Google's Customer Match consent requirements), not about the transport. But
the filter is wired only into the API transport. `export_google_csv` produces a file in
Google's own Customer Match CSV column layout, which the owner uploads into the same
`userLists` the API path writes — carrying the EEA rows the API path would have dropped, and
without even the `consent: {adUserData: CONSENT_GRANTED}` claim the API path attaches
(`google.py:429-433`), which is only truthful *because* of the upstream exclusion.

Note also that `export_google_csv` writes the plaintext email (`_csv_safe(v["email"])`,
`csv_exporter.py:172`) while the API path emits only SHA-256 — so the unfiltered door is
also the higher-exposure one.

**Why it is currently untested — the test suite encodes the gap as intended behaviour.**
`tests/unit/test_ads_eea_exclusion.py:82` is literally
`test_push_wires_the_filter_only_into_the_google_branch`, and it asserts on
`inspect.getsource(ads_push.push_segment_to_ads)` (`:88`). Nothing asserts the *destination*
invariant — "no EEA row reaches Google by any route". `tests/integration/test_ads_flag.py:95`
(`test_ads_flag_off_csv_export_baseline_unchanged`) explicitly pins the CSV export as
*unchanged* by the ads work, which is what froze the divergence in place.

**Concrete failing scenario.** A segment with 3 members: `country="US"`, `country="DE"`,
`country=""`.
- `push_segment_to_ads(db, site, "google", seg)` → `exclude_eea_rows` keeps 1 (US); DE and the blank are dropped fail-closed.
- `export_google_csv(db, seg)` → 3 data rows, including `person@firma.de` in plaintext, ready to upload into the same Customer Match list.

Expected: one destination, one consent posture.
Actual: 1 row vs 3 rows for the same segment and the same platform.

**Exact test that would catch it.** Unit lane, `tests/unit/test_ads_eea_exclusion.py`:

```python
async def test_the_google_csv_export_applies_the_same_eea_exclusion(monkeypatch):
    rows = [{"email": "a@us.example", "country": "US", ...},
            {"email": "b@firma.de",  "country": "DE", ...},
            {"email": "c@x.example", "country": "",   ...}]
    monkeypatch.setattr(csv_exporter, "_get_segment_visitors", AsyncMock(return_value=rows))
    csv_text = await csv_exporter.export_google_csv(db, "seg")
    assert "firma.de" not in csv_text          # currently present
    assert len(csv_text.strip().splitlines()) == 2   # header + 1
```

If the divergence is intentional, the test that belongs here instead is an explicit
"CSV export is out of scope for OQ4" assertion plus a UI warning — right now neither exists
and the difference is silent.

---

## G-12 — Meta reporting `num_received: 0` (nothing accepted) is reported to the user as a fully successful push

**Severity: MEDIUM.** Blast radius: every Meta audience push. A total upload rejection is
rendered as complete success, the connection is marked `connected`, and the
`AdAudienceLink.last_push_count` records contacts Meta never took.

**Location** `apps/api/services/ads/meta.py:363-365`:

```python
received = int(result.get("num_received") or 0)
invalid  = int(result.get("num_invalid_entries") or 0)
pushed   = max(0, (received or len(hashed_contacts)) - invalid)
```

**Mechanism.** `received or len(hashed_contacts)` is a falsy-fallback, and `0` is falsy.
The fallback exists for the case where Meta omits `num_received` entirely — a reasonable
default — but it cannot distinguish "the field is absent" from "the field is present and
says zero". `num_received: 0` means Meta accepted **nothing**; the expression turns that
into `pushed = len(hashed_contacts)`.

Downstream in `ads_push.py:337-343`, `if result.failed and not result.pushed:` is then
`False` on both counts, so the connection is set to `status="connected"`, `last_error=None`,
and the `AdAudienceLink` upsert records `last_push_count = len(contacts)`
(`ads_push.py:315-333`). The user sees a green push of N contacts into an empty audience.

The same falsy-fallback shape appears at `:363-364` for `num_invalid_entries` — harmless
there, since 0 is the desired default — which is likely why it was copied to the line above.

**Why it is currently untested.** `tests/unit/test_ads_meta.py:262`
(`test_invalid_entries_are_reported_as_failed`) is the only test that inspects the ack
arithmetic, and its stub returns `{"num_received": 5, "num_invalid_entries": 2}` — a
**nonzero** `num_received`, so the `or` fallback is never taken. `:275`
(`test_empty_contact_list_skips_the_upload_call`) returns before the arithmetic
(`meta.py:341-342`). No test supplies `num_received: 0`, an absent `num_received`, or
`num_received < len(contacts)` (a partial accept, which is likewise reported as
`len(contacts) - invalid`).

**Concrete failing scenario.** 500 contacts, Meta responds
`{"num_received": 0, "num_invalid_entries": 0}`:
- `received = 0`, `invalid = 0`, `pushed = max(0, (0 or 500) - 0) = 500`.
- `AudienceResult(pushed=500, failed=0)`.
- `ads_push.py:341` → `conn.status = "connected"`, `last_error = None`, `last_push_count = 500`.
- API response: `{"pushed": 500, "failed": 0, "errors": []}`.

Expected: `pushed = 0`, `failed = 500`, connection flagged, error surfaced.
Actual: reported as a complete success.

**Exact test that would catch it.** Unit lane, `tests/unit/test_ads_meta.py`:

```python
@pytest.mark.parametrize("ack,expect_pushed", [
    ({"num_received": 0, "num_invalid_entries": 0}, 0),     # accepted nothing
    ({"num_invalid_entries": 0}, 5),                        # field absent → fallback is correct
    ({"num_received": 3, "num_invalid_entries": 0}, 3),     # partial accept
])
async def test_upload_ack_counts_are_not_invented(real_mode, monkeypatch, ack, expect_pushed):
    monkeypatch.setattr(MetaAdsProvider, "_post", AsyncMock(return_value=ack))
    result = await MetaAdsProvider().create_or_update_audience(_Conn(), _Link("a1"), _contacts(5))
    assert result.pushed == expect_pushed        # first case currently returns 5
```

Fix direction: `received = result.get("num_received"); pushed = max(0, (len(hashed_contacts)
if received is None else int(received)) - invalid)`.

---

## Lower-confidence / partially verified

- **`record_gateway_visit` has no `dedup_key` and no retention story.** `agent_fetch_events` rows written by the public gateway are unconditional inserts (G-04). `tests/integration/test_retention_purge.py` mentions agent tables; I did not read it, so whether these rows are purged at 90 days is **UNVERIFIED**.
- **`human_only_visitor_filter` is documented as the single choke point** (`agent_visitor_filters.py:8-11`, "Every human-data query site imports and calls `human_only_visitor_filter()` instead of hand-copying `Visitor.is_agent_derived.is_(False)`"), but three sites hand-roll the raw predicate instead: `apps/api/agents/workspace_tools.py:251` and `:266`, and `apps/api/services/job_change_detector.py:557`. They therefore miss the second, later-added condition (the un-visited imported-contact exclusion). `tests/unit/test_imported_contact_filter.py:36` and `test_agent_company_resolution.py:337` assert the helper's *content*; nothing asserts that every human-data site *uses* it. A grep-based tripwire in the style of `test_agent_origin_exclusion.py`'s `_GUARDED_FILES` would close it. Whether those three sites are meant to be in scope is **UNVERIFIED** (they sit on the identity/AI surfaces, which sibling hunts own).
- **The beacon secret is one global value for all tenants.** `settings.beam_fetch_beacon_secret` (`routers/agents.py:51`) with a caller-chosen, existence-only-checked `payload.site_id` (`agent_fetch_beacon.py:92-96`) means any holder can write agent rows into any site. Consistent with the "edge middleware is trusted infrastructure" design, and the AC-H5-8 tripwire correctly limits the damage to non-identity rows — but it is the precondition that turns G-08's back-dating into a cross-tenant fabrication rather than a self-inflicted one. No per-site key derivation and no test asserting one.
- **`FetchBeaconIn` caps only `marker`** (`schemas/agents.py:76`, `max_length=32`); `site_id`, `user_agent`, and `path` are unbounded `str`. `site_id` is `String(50)` and `page_path` `String(500)` at the columns, so oversized values hit the same asymmetric fail-open as G-07 (rollup writes, fetch-event silently drops). Same fix; folded into G-07 rather than listed twice.
- **`persist_agent_visit`'s read-then-upsert for `page_paths`** (`agent_visit_persistence.py:113-135`) has a documented "narrow, accepted cosmetic race" for first-ever visits. What the docstring does not cover is that the race is no longer narrow once three writers (pixel, gateway, beacon) share the row. Not independently verified against a concurrency harness — **UNVERIFIED**.

---

## Summary

1. **G-01 (HIGH)** — the edge beacon passes `ip_address=""`, and `persist_agent_visit`'s `ON CONFLICT` writes it as `NULL` over the pixel's real IP, disabling both the verification and the company-resolution sweeps silently.
2. **G-02 (HIGH)** — the verification sweep only selects `ua-only` rows, so `ip-verified` is permanent while the rollup's single `ip_address` column keeps being overwritten; one genuine visit launders every later spoof, and a dataset-gap `ip-mismatch` never recovers.
3. **G-03 (HIGH)** — `CF-Connecting-IP` is trusted with no peer check, so a direct-to-origin caller picks the IP that verification judges and that company-resolution turns into a real `Company` + `IdentifiedVisitor` on any tenant.
4. **G-04 (MED-HIGH)** — the public unauthenticated gateway writes both agent tables with no `agent_detection_enabled` gate, no dedup key, and a caller-chosen vendor; **no test at any tier performs a real gateway write** (all patch `record_gateway_visit` or the persistence functions out).
5. **G-05 (MED-HIGH)** — a create-succeeds/upload-fails ad push never persists `AdAudienceLink`, orphaning the just-created Meta/Google audience and duplicating it on every retry; the only reuse tests run in mock mode, where the two-call sequence is bypassed.
6. **G-06 (HIGH)** — `ads_tasks._run` calls the same `push_segment_to_ads` that contains the `.delay()` branch, so an async ad push re-enqueues itself forever and never runs; `test_celery_worker_gate.py:184` asserts exactly that call enqueues.
7. **G-07 (MED-HIGH)** — `Event.page_path` has no `max_length` while `agent_fetch_events.page_path` is `String(500)`: an over-length path is stored by the rollup and silently dropped by the fetch-event insert, permanently desynchronising the two agent tables.
8. **G-08 (MED-HIGH)** — a CDN-cached render mints one stale beacon token whose decoded time is written to `created_at` with no plausibility bound, pushing the fetch outside the sweep's 180-minute lookback: zero handoff links, no error.
9. **G-09 (MED)** — `_URL_RE` requires `\w+://`, so `//openai.com/gptbot` or `openai.com/chatgpt-user` inside a comment bypasses the URL-stripping guard and classifies a generic bot as an on-demand vendor agent.
10. **G-10 (MED)** — the MCP route buffers the whole body via `await request.body()` before its size check, and `IngestBodySizeLimitMiddleware._GUARDED_PATHS` covers only `/ingest`, so a chunked body is unbounded in memory on a public route.
11. **G-11 (MED)** — the fail-closed EEA exclusion is wired into the Google API push only; `export_google_csv` ships the same segment's EEA rows in plaintext to the same Customer Match destination, and a test literally named `test_push_wires_the_filter_only_into_the_google_branch` freezes that in.
12. **G-12 (MED)** — `received or len(hashed_contacts)` treats Meta's `num_received: 0` as "field absent", reporting a totally rejected upload as a fully successful push of every contact.

Cross-cutting theme: **five of the twelve are silent failures on a fail-open path**
(G-01, G-06, G-07, G-08, G-12) — the write is swallowed or the count is invented, and the
surface reports success. The repo's own hard-won lesson ("a flag-gated feature is unproven
until the flag-ON path executes against real infra") applies twice over here: the public
gateway's write path and the ads Celery task body are executed by **no test at any tier**.

**Status:** DONE
**Summary:** 12 verified gaps in the agent-traffic / gateway-MCP / ads-CRM surface, ranked, each with file:line, the specific tests read and what they do assert, a concrete failing input, and the exact test that would catch it. Six are HIGH or MED-HIGH; three (G-04, G-06, G-11) are cases where the existing test suite actively encodes the defect as intended behaviour.
**Concerns/Blockers:** Findings are static-analysis only — no test was run and no external call was made, per the read-only constraint, so every "currently fails" claim is derived from reading the code and the tests rather than from execution. Five items in §Lower-confidence are marked UNVERIFIED. `tests/integration/test_retention_purge.py`, `tests/unit/test_agent_marker.py`, `tests/unit/test_agent_aggregator.py`, `tests/unit/test_agent_intent_signals`-equivalents and the three `apps/web/e2e/*.spec.ts` files were not read in full; `services/agent_marker.py`, `agent_intent_signals.py`, and `agent_aggregator.py` were read only partially, so gaps there are not covered by this report.
