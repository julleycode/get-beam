"""Names Beam uses for visitors, and where each rule lives."""

IDENTITY_STATUSES = (
    "anonymous",
    "candidate",
    "identified",
    "unresolvable",
    "vpn_filtered",
    "merged",
)
# Written by main 02-08-26 to 06-08-26; stored rows may still carry them.
RETIRED_IDENTITY_STATUSES = ("verified", "provider_candidate")

RECENTLY_ACTIVE_CONTACT_LABEL = "Recently active contact"

# term -> (plain meaning, threshold or "none")
GLOSSARY: dict[str, tuple[str, str]] = {
    "human visitor": ("A real person's visit, not an agent or an unvisited import", "none"),
    "identified": ("Matched to a confirmed identity", "none"),
    "candidate": ("A likely match that is not confirmed", "none"),
    "enriched": ("Profile details such as role and company were added", "none"),
    "qualified": ("A visitor worth acting on", "HIGH_INTENT"),
    "high intent": ("Intent score at or above the hot-visitor bar", "HIGH_INTENT"),
    "resolution-eligible": (
        "Beam may try to identify this visitor; some are waived below the floor",
        "RESOLUTION_FLOOR",
    ),
    "recently active contact": ("An imported contact seen on the site lately", "none"),
}

PREDICATE_HOMES: dict[str, str] = {
    "human visitor": "apps.api.services.agent_visitor_filters:human_only_visitor_filter",
    "identified": "apps.api.services.identity_classification:is_verified_identity",
    "identified (SQL)": "apps.api.definitions.predicates:identified_filter",
    "candidate (SQL)": "apps.api.definitions.predicates:candidate_filter",
    "high intent (SQL)": "apps.api.definitions.predicates:high_intent_filter",
    "enriched (SQL)": "apps.api.definitions.predicates:enriched_filter",
    "emailable": "apps.api.services.identity_classification:is_emailable_identity",
    "resolution-eligible": (
        "apps.api.services.resolution_eligibility:resolution_candidate_filter"
    ),
    "resolution intent gate": "apps.api.models.visitor:resolution_intent_filter",
}
