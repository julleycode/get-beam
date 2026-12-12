"""Unit tests for team-seat constants and pure membership helpers.

Covers:
- get_seat_limit() values vs the pricing copy + unknown-key fallback to free
- drift guard: PLAN_SEAT_LIMITS keys are a subset of PLAN_LIMITS keys
  (mirrors tests/unit/test_site_limit.py's guard for PLAN_SITE_LIMITS)
- ROLE_ORDER shape and the comparisons verify_site_access relies on
- invite_expired() boundary, naive/aware tolerance, and the None case
- a lapsed Max period resolves to 0 seats (entitlement expiry gates sharing)

All pure — no DB, unit lane only.
"""

from datetime import datetime, timedelta, timezone

import pytest

from apps.api.models.team_member import ROLE_ORDER, TEAM_INVITE_TTL_DAYS
from apps.api.services.billing import (
    PLAN_LIMITS,
    PLAN_SEAT_LIMITS,
    get_effective_plan,
    get_seat_limit,
)
from apps.api.services.team import invite_expired

pytestmark = pytest.mark.unit


class TestSeatLimits:
    def test_seat_limit_values_match_pricing_copy(self):
        """Max sells "5 team seats"; free and pro sell none."""
        assert get_seat_limit("free") == 0
        assert get_seat_limit("pro") == 0
        assert get_seat_limit("max") == 5

    def test_unknown_plan_falls_back_to_free(self):
        assert get_seat_limit("enterprise") == 0
        assert get_seat_limit("") == 0

    def test_drift_guard_seat_plan_keys_subset_of_plan_limits(self):
        """A plan tier can never exist in PLAN_SEAT_LIMITS but not PLAN_LIMITS."""
        assert set(PLAN_SEAT_LIMITS).issubset(set(PLAN_LIMITS))

    def test_drift_guard_no_negative_seats(self):
        assert all(v >= 0 for v in PLAN_SEAT_LIMITS.values())

    def test_lapsed_max_period_yields_zero_seats(self):
        """Owner downgrade/expiry suspends sharing: effective plan is free."""
        lapsed = datetime.now(timezone.utc) - timedelta(days=3)
        effective = get_effective_plan("max", lapsed)
        assert effective == "free"
        assert get_seat_limit(effective) == 0

    def test_live_max_period_keeps_seats(self):
        live = datetime.now(timezone.utc) + timedelta(days=10)
        assert get_seat_limit(get_effective_plan("max", live)) == 5


class TestRoleOrder:
    def test_role_order_shape(self):
        assert ROLE_ORDER == {"viewer": 0, "member": 1, "owner": 2}

    def test_viewer_below_member_below_owner(self):
        assert ROLE_ORDER["viewer"] < ROLE_ORDER["member"] < ROLE_ORDER["owner"]

    def test_viewer_fails_member_gate_member_passes(self):
        """Exactly the comparison verify_site_access makes."""
        assert ROLE_ORDER["viewer"] < ROLE_ORDER["member"]
        assert not ROLE_ORDER["member"] < ROLE_ORDER["member"]

    def test_no_membership_role_ever_clears_owner_gate(self):
        assert all(
            ROLE_ORDER[r] < ROLE_ORDER["owner"] for r in ("viewer", "member")
        )


class TestInviteExpiry:
    def test_none_is_not_expired(self):
        """A row with no invited_at must not lock out a legitimate token."""
        assert invite_expired(None) is False

    def test_fresh_invite_not_expired(self):
        assert invite_expired(datetime.now(timezone.utc)) is False

    def test_just_inside_ttl_not_expired(self):
        inside = datetime.now(timezone.utc) - timedelta(
            days=TEAM_INVITE_TTL_DAYS, hours=-1
        )
        assert invite_expired(inside) is False

    def test_just_outside_ttl_expired(self):
        outside = datetime.now(timezone.utc) - timedelta(
            days=TEAM_INVITE_TTL_DAYS, hours=1
        )
        assert invite_expired(outside) is True

    def test_naive_datetime_is_tolerated_as_utc(self):
        naive_old = datetime.utcnow() - timedelta(days=TEAM_INVITE_TTL_DAYS + 1)
        assert invite_expired(naive_old) is True
        naive_new = datetime.utcnow()
        assert invite_expired(naive_new) is False

    def test_ttl_is_fourteen_days(self):
        assert TEAM_INVITE_TTL_DAYS == 14
