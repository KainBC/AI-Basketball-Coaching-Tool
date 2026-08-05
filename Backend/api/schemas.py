from __future__ import annotations

from datetime import datetime
from typing import Optional, Literal
from pydantic import BaseModel, field_validator


# ── Team ─────────────────────────────────────────────────────────────────────

class TeamCreate(BaseModel):
    name: str
    slug: str

class TeamOut(BaseModel):
    id: str
    name: str
    slug: str
    created_at: datetime
    model_config = {"from_attributes": True}

class TeamMemberOut(BaseModel):
    user_id: str
    role: str
    invited_at: datetime
    accepted_at: Optional[datetime] = None
    model_config = {"from_attributes": True}

class MemberRoleUpdate(BaseModel):
    role: Literal["admin", "coach", "player"]

class TeamUpdate(BaseModel):
    name: Optional[str] = None
    slug: Optional[str] = None

class InviteCreate(BaseModel):
    email: str
    role: str = "coach"


# ── Game ─────────────────────────────────────────────────────────────────────

class GameStatus(str):
    pass

class GameCreate(BaseModel):
    title: str
    source_video_key: str
    recorded_at: Optional[datetime] = None

class GameOut(BaseModel):
    id: str
    team_id: str
    title: str
    status: str
    source_video_key: Optional[str] = None
    output_video_key: Optional[str] = None
    thumbnail_url: Optional[str] = None
    duration_seconds: Optional[float] = None
    progress: Optional[float] = None
    error_message: Optional[str] = None
    recorded_at: Optional[datetime] = None
    created_at: datetime
    model_config = {"from_attributes": True}

class UploadUrlOut(BaseModel):
    url: str
    key: str


# ── Clip ─────────────────────────────────────────────────────────────────────

class ClipCreate(BaseModel):
    title: str
    start_time: float
    end_time: float

    @field_validator("end_time")
    @classmethod
    def end_after_start(cls, v: float, info) -> float:
        if "start_time" in info.data and v <= info.data["start_time"]:
            raise ValueError("end_time must be greater than start_time")
        return v

class ClipOut(BaseModel):
    id: str
    game_id: str
    created_by: str
    title: str
    start_time: float
    end_time: float
    created_at: datetime
    model_config = {"from_attributes": True}


# ── Comment ───────────────────────────────────────────────────────────────────

class CommentCreate(BaseModel):
    body: str
    clip_id: Optional[str] = None
    timestamp_ref: Optional[float] = None

class ReactionOut(BaseModel):
    id: str
    user_id: str
    emoji: str
    model_config = {"from_attributes": True}

class CommentOut(BaseModel):
    id: str
    game_id: str
    clip_id: Optional[str] = None
    author_id: str
    body: str
    timestamp_ref: Optional[float] = None
    created_at: datetime
    reactions: list[ReactionOut] = []
    model_config = {"from_attributes": True}

class ReactionToggle(BaseModel):
    emoji: str


# ── Error ─────────────────────────────────────────────────────────────────────

class ErrorOut(BaseModel):
    error: str
    code: str
