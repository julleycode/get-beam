"""Shared visitor predicates. Never import this from ``apps/api/models``."""

from apps.api.definitions.intent_bands import HIGH_INTENT
from apps.api.models.visitor import Visitor, resolution_intent_filter
from apps.api.services.agent_visitor_filters import human_only_visitor_filter
from apps.api.services.identity_classification import (
    is_emailable_identity,
    is_verified_identity,
)
from apps.api.services.resolution_eligibility import resolution_candidate_filter

__all__ = [
    "candidate_filter",
    "enriched_filter",
    "high_intent_filter",
    "human_only_visitor_filter",
    "identified_filter",
    "is_emailable_identity",
    "is_verified_identity",
    "resolution_candidate_filter",
    "resolution_intent_filter",
]


def identified_filter():
    return Visitor.identity_status == "identified"


def candidate_filter():
    return Visitor.identity_status == "candidate"


def high_intent_filter():
    return Visitor.intent_score >= HIGH_INTENT


def enriched_filter():
    return Visitor.enrichment_status == "enriched"
