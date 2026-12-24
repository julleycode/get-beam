"""Go-to-market plan shapes. LLM output is capped by ``services/gtm_plan.sanitize_plan``;
these models cap owner edits arriving over the API."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

PLAN_SCHEMA_VERSION = 1

STATEMENT_MAX = 600
TITLE_MAX = 160
STEP_MAX = 300
MAX_STEPS = 5

PlayChannel = Literal["outbound", "inbound", "agents"]
PLAY_CHANNELS: tuple[PlayChannel, ...] = ("outbound", "inbound", "agents")

Step = Annotated[str, StringConstraints(max_length=STEP_MAX)]


class GtmPlay(BaseModel):
    channel: PlayChannel
    title: str = Field(default="", max_length=TITLE_MAX)
    why: str = Field(default="", max_length=STATEMENT_MAX)
    message: str = Field(default="", max_length=STATEMENT_MAX)
    steps: list[Step] = Field(default_factory=list, max_length=MAX_STEPS)


class GtmPlan(BaseModel):
    target_buyer: str = Field(default="", max_length=STATEMENT_MAX)
    positioning: str = Field(default="", max_length=STATEMENT_MAX)
    key_message: str = Field(default="", max_length=STATEMENT_MAX)
    # Exactly one play per channel, in PLAY_CHANNELS order.
    plays: list[GtmPlay] = Field(default_factory=list, max_length=len(PLAY_CHANNELS))


class GtmPlanOut(BaseModel):
    site_id: str
    plan: GtmPlan | None = None
    generated_at: str | None = None
    # False until the owner has confirmed a site profile; generation needs one.
    has_profile: bool
