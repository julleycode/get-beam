"""Response models for the engage track record. Counts only, no person fields."""

from pydantic import BaseModel, ConfigDict


class StrategyTrackRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    strategy: str
    sends: int
    replies: int
    positive_outcomes: int
    # Distinct contacts observed, and how many of them reacted.
    sample_n: int
    positive_contacts: int
    positive_rate: float


class TrackRecordResponse(BaseModel):
    site_id: str
    strategies: list[StrategyTrackRecord]
