from __future__ import annotations

import enum
import uuid
from sqlalchemy import Column, String, Float, DateTime, ForeignKey, Enum, Text, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from Backend.api.database import Base


class TeamRole(str, enum.Enum):
    admin = "admin"
    coach = "coach"
    player = "player"


class GameStatus(str, enum.Enum):
    uploading = "uploading"
    processing = "processing"
    ready = "ready"
    failed = "failed"


def _uuid() -> str:
    return str(uuid.uuid4())


class Team(Base):
    __tablename__ = "teams"
    id = Column(String, primary_key=True, default=_uuid)
    name = Column(String, nullable=False)
    slug = Column(String, nullable=False, unique=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    members = relationship("TeamMember", back_populates="team", cascade="all, delete-orphan")
    games = relationship("Game", back_populates="team", cascade="all, delete-orphan")


class TeamMember(Base):
    __tablename__ = "team_members"
    __table_args__ = (UniqueConstraint("team_id", "user_id", name="uq_team_member"),)
    id = Column(String, primary_key=True, default=_uuid)
    team_id = Column(String, ForeignKey("teams.id"), nullable=False)
    user_id = Column(String, nullable=False, index=True)
    role = Column(Enum(TeamRole), nullable=False)
    invited_at = Column(DateTime(timezone=True), server_default=func.now())
    accepted_at = Column(DateTime(timezone=True), nullable=True)

    team = relationship("Team", back_populates="members")


class Game(Base):
    __tablename__ = "games"
    id = Column(String, primary_key=True, default=_uuid)
    team_id = Column(String, ForeignKey("teams.id"), nullable=False, index=True)
    title = Column(String, nullable=False)
    recorded_at = Column(DateTime(timezone=True), nullable=True)
    status = Column(Enum(GameStatus), nullable=False, default=GameStatus.uploading)
    source_video_key = Column(String, nullable=True)
    output_video_key = Column(String, nullable=True)
    thumbnail_key = Column(String, nullable=True)
    duration_seconds = Column(Float, nullable=True)
    progress = Column(Float, nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    team = relationship("Team", back_populates="games")
    clips = relationship("Clip", back_populates="game", cascade="all, delete-orphan")
    comments = relationship("Comment", back_populates="game", cascade="all, delete-orphan")


class Clip(Base):
    __tablename__ = "clips"
    id = Column(String, primary_key=True, default=_uuid)
    game_id = Column(String, ForeignKey("games.id"), nullable=False)
    created_by = Column(String, nullable=False)
    title = Column(String, nullable=False)
    start_time = Column(Float, nullable=False)
    end_time = Column(Float, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    game = relationship("Game", back_populates="clips")
    comments = relationship("Comment", back_populates="clip")


class Comment(Base):
    __tablename__ = "comments"
    id = Column(String, primary_key=True, default=_uuid)
    game_id = Column(String, ForeignKey("games.id"), nullable=False, index=True)
    clip_id = Column(String, ForeignKey("clips.id", ondelete="SET NULL"), nullable=True)
    author_id = Column(String, nullable=False)
    body = Column(Text, nullable=False)
    timestamp_ref = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    game = relationship("Game", back_populates="comments")
    clip = relationship("Clip", back_populates="comments")
    reactions = relationship("Reaction", back_populates="comment", cascade="all, delete-orphan")


class Reaction(Base):
    __tablename__ = "reactions"
    __table_args__ = (UniqueConstraint("comment_id", "user_id", "emoji", name="uq_reaction"),)
    id = Column(String, primary_key=True, default=_uuid)
    comment_id = Column(String, ForeignKey("comments.id"), nullable=False, index=True)
    user_id = Column(String, nullable=False)
    emoji = Column(String, nullable=False)

    comment = relationship("Comment", back_populates="reactions")
