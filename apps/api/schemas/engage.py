"""Response models for the engage track record. Counts only, no person fields."""

from pydantic import BaseModel


class StrategyTrackRecord(BaseModel):
    strategy: str
    sends: int
    replies: int
    positive_outcomes: int
    # Distinct contacts observed, and how many of them reacted.
    sample_n: int
    positive_contacts: int
    # None while there are too few contacts for a rate to mean anything.
    positive_rate: float | None


class TrackRecordResponse(BaseModel):
    site_id: str
    strategies: list[StrategyTrackRecord]
