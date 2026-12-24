"""Response models for the Engage track record (engage-learning-agent Phase 2)."""

from pydantic import BaseModel


class PlaybookTrackRecordOut(BaseModel):
    strategy: str
    label: str
    sends: int
    replies_back: int
    positive_outcomes: int
    # Distinct contacts, not events.
    sample_size: int
    # None = no contact could be identified, which is not the same as 0%.
    positive_rate: float | None


class EngageTrackRecordOut(BaseModel):
    site_id: str
    # Lets the dashboard tell "measurement is off" from "nothing measured yet".
    capture_enabled: bool
    # Fewest contacts for which a rate means anything. Below it, show no rate.
    min_sample_size: int
    playbooks: list[PlaybookTrackRecordOut]
