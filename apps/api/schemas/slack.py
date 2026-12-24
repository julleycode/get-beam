"""Response schemas for /api/v1/slack (slack-approval).

The web client is built against these shapes exactly — change them only
together with apps/web.
"""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel


class SlackConnectionStatus(BaseModel):
    connected: bool
    status: Literal["not_connected", "connected", "error"]
    team_name: Optional[str] = None
    channel_name: Optional[str] = None
    owner_linked: bool = False
    connected_at: Optional[datetime] = None


class SlackConnectResponse(BaseModel):
    authorize_url: str


class SlackOkResponse(BaseModel):
    ok: bool
