"""Team seats request/response schemas."""

import uuid
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, EmailStr

TeamRole = Literal["member", "viewer"]


class TeamInviteCreate(BaseModel):
    email: EmailStr
    role: TeamRole = "member"


class TeamRoleUpdate(BaseModel):
    role: TeamRole


class TeamMemberOut(BaseModel):
    """A seat on the CALLER's own account (owner view)."""

    id: uuid.UUID
    email: str
    role: str
    status: str
    invited_at: Optional[datetime] = None
    accepted_at: Optional[datetime] = None
    member_name: Optional[str] = None
    member_avatar_url: Optional[str] = None
    # Read-time expiry (no cron). An expired pending invite still holds a seat
    # until the owner revokes it.
    expired: bool = False
    # Present only on pending invites — the copyable link. Email delivery is
    # best-effort, so this is the actual mechanism.
    accept_url: Optional[str] = None


class TeamMembershipOut(BaseModel):
    """A team the caller BELONGS to (member view)."""

    id: uuid.UUID
    owner_name: Optional[str] = None
    owner_email: str
    role: str
    accepted_at: Optional[datetime] = None


class TeamOut(BaseModel):
    members: list[TeamMemberOut]
    memberships: list[TeamMembershipOut]
    seats_used: int
    seat_limit: int
    plan: str


class TeamInvitePreview(BaseModel):
    """Public, pre-auth landing-page payload. Never returns a full email."""

    valid: bool
    expired: bool = False
    owner_name: Optional[str] = None
    role: Optional[str] = None
    invited_email_masked: Optional[str] = None


class TeamAcceptRequest(BaseModel):
    token: str


class TeamAcceptResponse(BaseModel):
    id: uuid.UUID
    owner_name: Optional[str] = None
    owner_email: str
    role: str
    status: str
