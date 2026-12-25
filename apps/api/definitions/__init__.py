"""One home for thresholds and vocabulary.

Import-free on purpose: ``models/visitor.py`` reads from here. SQL predicates
live in ``definitions.predicates``, which this package must never import.
"""

from .intent_bands import (
    DEEP_SIGNAL,
    DISPLAY_STRONG,
    HIGH_INTENT,
    INTENT_BANDS,
    RESOLUTION_FLOOR,
)
from .vocabulary import (
    GLOSSARY,
    IDENTITY_STATUSES,
    PREDICATE_HOMES,
    RECENTLY_ACTIVE_CONTACT_LABEL,
    RETIRED_IDENTITY_STATUSES,
)

__all__ = [
    "DEEP_SIGNAL",
    "DISPLAY_STRONG",
    "GLOSSARY",
    "HIGH_INTENT",
    "IDENTITY_STATUSES",
    "INTENT_BANDS",
    "PREDICATE_HOMES",
    "RECENTLY_ACTIVE_CONTACT_LABEL",
    "RESOLUTION_FLOOR",
    "RETIRED_IDENTITY_STATUSES",
]
