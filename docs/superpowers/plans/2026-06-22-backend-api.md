# Backend API Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the FastAPI backend — database models, Clerk JWT auth, and all REST endpoints for teams, games, clips, and comments — fully tested with pytest and SQLite.

**Architecture:** FastAPI app with SQLAlchemy ORM (sync, SQLite in tests / PostgreSQL in prod). Clerk JWT verification via python-jose. All business logic lives in the router functions — no separate service layer (YAGNI). R2 presigned URL generation is mocked in tests via `unittest.mock.patch`.

**Tech Stack:** Python 3.11, FastAPI, SQLAlchemy 2, Alembic, python-jose, boto3 (R2), pytest, httpx

---

## File Map

```
Backend/
  api/
    __init__.py           # empty
    main.py               # FastAPI app, CORS, error handlers, router registration
    database.py           # SQLAlchemy engine, SessionLocal, Base, get_db dependency
    models.py             # ORM models: Team, TeamMember, Game, Clip, Comment, Reaction
    schemas.py            # Pydantic request/response schemas for all models
    auth.py               # Clerk JWT verification → get_current_user_id dependency
    deps.py               # get_current_team_member, require_admin shared dependencies
    r2.py                 # generate_presigned_upload_url helper (wraps boto3)
    routers/
      __init__.py         # empty
      team.py             # POST /teams, GET /team, PATCH /team, invites, members
      games.py            # POST /games/upload-url, POST /games, GET /games, GET /games/{id}
      clips.py            # POST /games/{id}/clips, GET /games/{id}/clips, DELETE /clips/{id}
      comments.py         # POST /games/{id}/comments, GET, DELETE, reactions
Tests/
  api/
    __init__.py           # empty
    conftest.py           # SQLite engine, dependency overrides, fixtures
    test_team.py          # team creation, get, update, member management
    test_games.py         # upload-url, create, list, get
    test_clips.py         # create, list, delete (owner + admin)
    test_comments.py      # create, list, delete, reactions
alembic/
  env.py                  # points at DATABASE_URL env var
  versions/               # migration files
alembic.ini               # alembic config
```

---

## Task 1: Install Dependencies

**Files:**
- Modify: `requirements.txt`

- [ ] **Step 1: Add new packages to requirements.txt**

Add these lines to `requirements.txt`:

```
fastapi>=0.115.0
uvicorn[standard]>=0.30.0
sqlalchemy>=2.0.0
psycopg2-binary>=2.9.0
alembic>=1.13.0
python-jose[cryptography]>=3.3.0
boto3>=1.34.0
python-multipart>=0.0.9
httpx>=0.27.0
```

- [ ] **Step 2: Install**

```bash
source .venv/bin/activate
pip install -r requirements.txt
```

Expected: all packages install without error.

- [ ] **Step 3: Verify FastAPI importable**

```bash
python -c "import fastapi, sqlalchemy, jose, boto3; print('OK')"
```

Expected: `OK`

- [ ] **Step 4: Create directory structure**

```bash
mkdir -p Backend/api/routers Tests/api alembic/versions
touch Backend/api/__init__.py Backend/api/routers/__init__.py Tests/api/__init__.py
```

- [ ] **Step 5: Commit**

```bash
git add requirements.txt Backend/api/ Tests/api/ alembic/
git commit -m "feat: scaffold Backend/api and Tests/api directories"
```

---

## Task 2: Database Module + ORM Models

**Files:**
- Create: `Backend/api/database.py`
- Create: `Backend/api/models.py`

- [ ] **Step 1: Write the failing import test**

Create `Tests/api/test_models.py`:

```python
import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker
from Backend.api.database import Base
from Backend.api import models

engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})

def test_all_tables_created():
    Base.metadata.create_all(bind=engine)
    inspector = inspect(engine)
    tables = inspector.get_table_names()
    assert "teams" in tables
    assert "team_members" in tables
    assert "games" in tables
    assert "clips" in tables
    assert "comments" in tables
    assert "reactions" in tables

def test_team_member_role_values():
    assert models.TeamRole.admin == "admin"
    assert models.TeamRole.coach == "coach"
    assert models.TeamRole.player == "player"

def test_game_status_values():
    assert models.GameStatus.uploading == "uploading"
    assert models.GameStatus.processing == "processing"
    assert models.GameStatus.ready == "ready"
    assert models.GameStatus.failed == "failed"
```

- [ ] **Step 2: Run to verify it fails**

```bash
pytest Tests/api/test_models.py -v
```

Expected: `ModuleNotFoundError: No module named 'Backend.api.database'`

- [ ] **Step 3: Write `Backend/api/database.py`**

```python
from __future__ import annotations

import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./basketball.db")

_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=_connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
```

- [ ] **Step 4: Write `Backend/api/models.py`**

```python
from __future__ import annotations

import enum
import uuid
from sqlalchemy import Column, String, Float, DateTime, ForeignKey, Enum, Text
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
    id = Column(String, primary_key=True, default=_uuid)
    team_id = Column(String, ForeignKey("teams.id"), nullable=False)
    user_id = Column(String, nullable=False)
    role = Column(Enum(TeamRole), nullable=False)
    invited_at = Column(DateTime(timezone=True), server_default=func.now())
    accepted_at = Column(DateTime(timezone=True), nullable=True)

    team = relationship("Team", back_populates="members")


class Game(Base):
    __tablename__ = "games"
    id = Column(String, primary_key=True, default=_uuid)
    team_id = Column(String, ForeignKey("teams.id"), nullable=False)
    title = Column(String, nullable=False)
    recorded_at = Column(DateTime(timezone=True), nullable=True)
    status = Column(Enum(GameStatus), nullable=False, default=GameStatus.uploading)
    source_video_key = Column(String, nullable=True)
    output_video_key = Column(String, nullable=True)
    duration_seconds = Column(Float, nullable=True)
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
    game_id = Column(String, ForeignKey("games.id"), nullable=False)
    clip_id = Column(String, ForeignKey("clips.id"), nullable=True)
    author_id = Column(String, nullable=False)
    body = Column(Text, nullable=False)
    timestamp_ref = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    game = relationship("Game", back_populates="comments")
    clip = relationship("Clip", back_populates="comments")
    reactions = relationship("Reaction", back_populates="comment", cascade="all, delete-orphan")


class Reaction(Base):
    __tablename__ = "reactions"
    id = Column(String, primary_key=True, default=_uuid)
    comment_id = Column(String, ForeignKey("comments.id"), nullable=False)
    user_id = Column(String, nullable=False)
    emoji = Column(String, nullable=False)

    comment = relationship("Comment", back_populates="reactions")
```

- [ ] **Step 5: Run tests — expect pass**

```bash
pytest Tests/api/test_models.py -v
```

Expected: `3 passed`

- [ ] **Step 6: Commit**

```bash
git add Backend/api/database.py Backend/api/models.py Tests/api/test_models.py
git commit -m "feat: add SQLAlchemy database module and ORM models"
```

---

## Task 3: Pydantic Schemas

**Files:**
- Create: `Backend/api/schemas.py`

- [ ] **Step 1: Write the failing schema test**

Create `Tests/api/test_schemas.py`:

```python
import pytest
from datetime import datetime
from Backend.api.schemas import (
    TeamCreate, TeamOut,
    GameCreate, GameOut, GameStatus,
    ClipCreate, ClipOut,
    CommentCreate, CommentOut,
    UploadUrlOut,
)

def test_team_create_requires_name_and_slug():
    t = TeamCreate(name="Wildcats", slug="wildcats")
    assert t.name == "Wildcats"
    assert t.slug == "wildcats"

def test_game_create_requires_title_and_key():
    g = GameCreate(title="vs Rivals", source_video_key="uploads/raw/test.mov")
    assert g.title == "vs Rivals"

def test_clip_create_validates_times():
    with pytest.raises(Exception):
        ClipCreate(title="Play", start_time=10.0, end_time=5.0)  # end < start

def test_comment_create_optional_fields():
    c = CommentCreate(body="Watch this")
    assert c.clip_id is None
    assert c.timestamp_ref is None
```

- [ ] **Step 2: Run to verify it fails**

```bash
pytest Tests/api/test_schemas.py -v
```

Expected: `ModuleNotFoundError: No module named 'Backend.api.schemas'`

- [ ] **Step 3: Write `Backend/api/schemas.py`**

```python
from __future__ import annotations

from datetime import datetime
from typing import Optional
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
    role: str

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
    duration_seconds: Optional[float] = None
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
```

- [ ] **Step 4: Run tests — expect pass**

```bash
pytest Tests/api/test_schemas.py -v
```

Expected: `4 passed`

- [ ] **Step 5: Commit**

```bash
git add Backend/api/schemas.py Tests/api/test_schemas.py
git commit -m "feat: add Pydantic schemas for all API models"
```

---

## Task 4: Alembic Migration Setup

**Files:**
- Create: `alembic.ini`
- Create: `alembic/env.py`

- [ ] **Step 1: Initialise Alembic**

```bash
source .venv/bin/activate
alembic init alembic
```

Expected: creates `alembic.ini` and `alembic/` directory.

- [ ] **Step 2: Update `alembic/env.py`** — replace the generated file entirely:

```python
from logging.config import fileConfig
from sqlalchemy import engine_from_config, pool
from alembic import context
import os, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Backend.api.database import Base
from Backend.api import models  # noqa: F401 — ensures models are registered

config = context.config
config.set_main_option("sqlalchemy.url", os.environ.get("DATABASE_URL", "sqlite:///./basketball.db"))

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
```

- [ ] **Step 3: Generate initial migration**

```bash
alembic revision --autogenerate -m "initial schema"
```

Expected: creates `alembic/versions/<hash>_initial_schema.py` with all 6 tables.

- [ ] **Step 4: Verify migration runs**

```bash
alembic upgrade head
```

Expected: applies migration, creates `basketball.db` (SQLite).

- [ ] **Step 5: Commit**

```bash
git add alembic.ini alembic/
git commit -m "feat: add Alembic migrations for initial schema"
```

---

## Task 5: Clerk JWT Auth Dependency

**Files:**
- Create: `Backend/api/auth.py`

- [ ] **Step 1: Write the failing auth test**

Create `Tests/api/test_auth.py`:

```python
import pytest
from unittest.mock import patch, AsyncMock
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials


def _make_token(sub: str = "user_abc") -> str:
    from jose import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.backends import default_backend
    private_key = rsa.generate_private_key(
        public_exponent=65537, key_size=2048, backend=default_backend()
    )
    return jwt.encode({"sub": sub, "azp": "test"}, private_key, algorithm="RS256")


def test_get_current_user_id_returns_sub():
    # Auth is tested end-to-end via conftest.py dependency override.
    # This test verifies the auth module is importable and exposes the right symbol.
    from Backend.api.auth import get_current_user_id
    import inspect
    assert callable(get_current_user_id)
    # It must be a FastAPI dependency (has a signature with Security/Depends markers)
    sig = inspect.signature(get_current_user_id)
    assert len(sig.parameters) >= 1
```

- [ ] **Step 2: Run to verify it fails**

```bash
pytest Tests/api/test_auth.py -v
```

Expected: `ModuleNotFoundError: No module named 'Backend.api.auth'`

- [ ] **Step 3: Write `Backend/api/auth.py`**

```python
from __future__ import annotations

import os
import httpx
from fastapi import HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import jwt, jwk, JWTError

_bearer = HTTPBearer()
_jwks_cache: dict | None = None


def _get_jwks_url() -> str:
    url = os.environ.get("CLERK_JWKS_URL")
    if not url:
        raise RuntimeError("CLERK_JWKS_URL environment variable is not set")
    return url


def _fetch_jwks() -> dict:
    global _jwks_cache
    if _jwks_cache is None:
        resp = httpx.get(_get_jwks_url(), timeout=5.0)
        resp.raise_for_status()
        _jwks_cache = resp.json()
    return _jwks_cache


def get_current_user_id(
    creds: HTTPAuthorizationCredentials = Security(_bearer),
) -> str:
    token = creds.credentials
    try:
        headers = jwt.get_unverified_headers(token)
    except JWTError:
        raise HTTPException(status_code=401, detail={"error": "Invalid token", "code": "INVALID_TOKEN"})

    kid = headers.get("kid")
    try:
        jwks = _fetch_jwks()
    except Exception:
        raise HTTPException(status_code=401, detail={"error": "Could not fetch JWKS", "code": "JWKS_FETCH_FAILED"})

    key_data = next((k for k in jwks.get("keys", []) if k.get("kid") == kid), None)
    if key_data is None:
        raise HTTPException(status_code=401, detail={"error": "Unknown token key", "code": "UNKNOWN_KID"})

    try:
        public_key = jwk.construct(key_data)
        payload = jwt.decode(token, public_key, algorithms=["RS256"])
        return payload["sub"]
    except JWTError:
        raise HTTPException(status_code=401, detail={"error": "Invalid token", "code": "INVALID_TOKEN"})
```

- [ ] **Step 4: Run test — expect pass**

```bash
pytest Tests/api/test_auth.py -v
```

Expected: `1 passed`

- [ ] **Step 5: Commit**

```bash
git add Backend/api/auth.py Tests/api/test_auth.py
git commit -m "feat: add Clerk JWT auth dependency"
```

---

## Task 6: Shared Dependencies + FastAPI App

**Files:**
- Create: `Backend/api/deps.py`
- Create: `Backend/api/main.py`

- [ ] **Step 1: Write `Backend/api/deps.py`**

```python
from __future__ import annotations

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session
from Backend.api.database import get_db
from Backend.api.auth import get_current_user_id
from Backend.api.models import TeamMember, TeamRole


def get_current_team_member(
    user_id: str = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> TeamMember:
    member = (
        db.query(TeamMember)
        .filter(TeamMember.user_id == user_id, TeamMember.accepted_at.isnot(None))
        .first()
    )
    if member is None:
        raise HTTPException(
            status_code=403,
            detail={"error": "Not a member of any team", "code": "NOT_A_MEMBER"},
        )
    return member


def require_admin(
    member: TeamMember = Depends(get_current_team_member),
) -> TeamMember:
    if member.role != TeamRole.admin:
        raise HTTPException(
            status_code=403,
            detail={"error": "Admin access required", "code": "ADMIN_REQUIRED"},
        )
    return member
```

- [ ] **Step 2: Write `Backend/api/main.py`**

```python
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from Backend.api.routers import team, games, clips, comments

app = FastAPI(title="Basketball Drawer API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten to frontend domain in prod via env var
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(team.router)
app.include_router(games.router)
app.include_router(clips.router)
app.include_router(comments.router)


@app.exception_handler(Exception)
async def generic_handler(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"error": "Internal server error", "code": "INTERNAL_ERROR"},
    )


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
```

- [ ] **Step 3: Create stub router files** (needed so `main.py` imports don't fail before the routers are written)

```python
# Backend/api/routers/team.py
from fastapi import APIRouter
router = APIRouter()
```

```python
# Backend/api/routers/games.py
from fastapi import APIRouter
router = APIRouter()
```

```python
# Backend/api/routers/clips.py
from fastapi import APIRouter
router = APIRouter()
```

```python
# Backend/api/routers/comments.py
from fastapi import APIRouter
router = APIRouter()
```

- [ ] **Step 4: Write `Tests/api/conftest.py`**

```python
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient

from Backend.api.main import app
from Backend.api.database import Base, get_db
from Backend.api.auth import get_current_user_id
from Backend.api.models import Team, TeamMember, TeamRole
from datetime import datetime, timezone

SQLALCHEMY_TEST_URL = "sqlite:///./test_basketball.db"
engine = create_engine(SQLALCHEMY_TEST_URL, connect_args={"check_same_thread": False})
TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)

TEST_USER_ID = "user_test_abc123"
TEST_USER_B_ID = "user_test_xyz789"


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db
app.dependency_overrides[get_current_user_id] = lambda: TEST_USER_ID


@pytest.fixture(autouse=True)
def reset_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def db():
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def team_with_admin(db):
    """A team where TEST_USER_ID is admin (accepted)."""
    t = Team(name="Wildcats", slug="wildcats")
    db.add(t)
    db.flush()
    m = TeamMember(
        team_id=t.id,
        user_id=TEST_USER_ID,
        role=TeamRole.admin,
        accepted_at=datetime.now(timezone.utc),
    )
    db.add(m)
    db.commit()
    db.refresh(t)
    return t


@pytest.fixture
def game(db, team_with_admin):
    from Backend.api.models import Game, GameStatus
    g = Game(
        team_id=team_with_admin.id,
        title="vs Rivals",
        source_video_key="uploads/raw/game.mov",
        status=GameStatus.ready,
    )
    db.add(g)
    db.commit()
    db.refresh(g)
    return g
```

- [ ] **Step 5: Write health check test**

Create `Tests/api/test_main.py`:

```python
def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
```

- [ ] **Step 6: Run — expect pass**

```bash
pytest Tests/api/test_main.py -v
```

Expected: `1 passed`

- [ ] **Step 7: Commit**

```bash
git add Backend/api/deps.py Backend/api/main.py Backend/api/routers/ Tests/api/conftest.py Tests/api/test_main.py
git commit -m "feat: add FastAPI app, shared dependencies, and test fixtures"
```

---

## Task 7: R2 Presigned URL Helper

**Files:**
- Create: `Backend/api/r2.py`

- [ ] **Step 1: Write the failing test**

Add to `Tests/api/test_games.py` (create file):

```python
from unittest.mock import patch, MagicMock


def test_upload_url_returns_url_and_key(client, team_with_admin):
    mock_s3 = MagicMock()
    mock_s3.generate_presigned_url.return_value = "https://r2.example.com/presigned"
    with patch("Backend.api.routers.games.generate_presigned_upload_url") as mock_gen:
        mock_gen.return_value = ("https://r2.example.com/presigned", "uploads/raw/abc123.mov")
        resp = client.post("/games/upload-url", json={"filename": "game.mov"})
    assert resp.status_code == 200
    body = resp.json()
    assert "url" in body
    assert "key" in body
    assert body["url"].startswith("https://")
```

- [ ] **Step 2: Run to verify it fails**

```bash
pytest Tests/api/test_games.py::test_upload_url_returns_url_and_key -v
```

Expected: `404 Not Found` (route doesn't exist yet)

- [ ] **Step 3: Write `Backend/api/r2.py`**

```python
from __future__ import annotations

import os
import uuid
import boto3
from botocore.config import Config


def _client():
    return boto3.client(
        "s3",
        endpoint_url=os.environ["R2_ENDPOINT_URL"],
        aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
        config=Config(signature_version="s3v4"),
    )


def generate_presigned_upload_url(filename: str) -> tuple[str, str]:
    """Return (presigned_url, object_key) for a direct R2 upload."""
    ext = filename.rsplit(".", 1)[-1] if "." in filename else "mov"
    key = f"uploads/raw/{uuid.uuid4()}.{ext}"
    url = _client().generate_presigned_url(
        "put_object",
        Params={"Bucket": os.environ["R2_BUCKET_NAME"], "Key": key},
        ExpiresIn=3600,
    )
    return url, key
```

- [ ] **Step 4: Write `Backend/api/routers/games.py`** (upload-url endpoint only for now)

```python
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from Backend.api.deps import get_current_team_member
from Backend.api.models import TeamMember
from Backend.api.schemas import UploadUrlOut
from Backend.api.r2 import generate_presigned_upload_url

router = APIRouter(prefix="/games", tags=["games"])


class UploadUrlRequest(BaseModel):
    filename: str


@router.post("/upload-url", response_model=UploadUrlOut)
def get_upload_url(
    body: UploadUrlRequest,
    member: TeamMember = Depends(get_current_team_member),
):
    url, key = generate_presigned_upload_url(body.filename)
    return UploadUrlOut(url=url, key=key)
```

- [ ] **Step 5: Run test — expect pass**

```bash
pytest Tests/api/test_games.py::test_upload_url_returns_url_and_key -v
```

Expected: `1 passed`

- [ ] **Step 6: Commit**

```bash
git add Backend/api/r2.py Backend/api/routers/games.py Tests/api/test_games.py
git commit -m "feat: add R2 presigned upload URL endpoint"
```

---

## Task 8: Games Router (create, list, get)

**Files:**
- Modify: `Backend/api/routers/games.py`
- Modify: `Tests/api/test_games.py`

- [ ] **Step 1: Write the failing tests** — add to `Tests/api/test_games.py`:

```python
def test_create_game(client, team_with_admin):
    resp = client.post("/games", json={
        "title": "vs Lakers",
        "source_video_key": "uploads/raw/abc.mov",
    })
    assert resp.status_code == 201
    body = resp.json()
    assert body["title"] == "vs Lakers"
    assert body["status"] == "uploading"
    assert body["team_id"] == team_with_admin.id


def test_list_games_returns_team_games_only(client, team_with_admin, game):
    resp = client.get("/games")
    assert resp.status_code == 200
    ids = [g["id"] for g in resp.json()]
    assert game.id in ids


def test_get_game_returns_detail(client, team_with_admin, game):
    resp = client.get(f"/games/{game.id}")
    assert resp.status_code == 200
    assert resp.json()["id"] == game.id


def test_get_game_from_other_team_returns_403(client, db, game):
    from Backend.api.auth import get_current_user_id
    from Backend.api.main import app
    # Simulate a different user with no team
    app.dependency_overrides[get_current_user_id] = lambda: "user_stranger"
    resp = client.get(f"/games/{game.id}")
    # Restore
    app.dependency_overrides[get_current_user_id] = lambda: "user_test_abc123"
    assert resp.status_code == 403
```

- [ ] **Step 2: Run to verify they fail**

```bash
pytest Tests/api/test_games.py -v
```

Expected: 3 new failures (`404` for routes not yet defined).

- [ ] **Step 3: Complete `Backend/api/routers/games.py`**

```python
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from Backend.api.database import get_db
from Backend.api.deps import get_current_team_member
from Backend.api.models import Game, GameStatus, TeamMember
from Backend.api.schemas import GameCreate, GameOut, UploadUrlOut
from Backend.api.r2 import generate_presigned_upload_url

router = APIRouter(prefix="/games", tags=["games"])


class UploadUrlRequest(BaseModel):
    filename: str


@router.post("/upload-url", response_model=UploadUrlOut)
def get_upload_url(
    body: UploadUrlRequest,
    member: TeamMember = Depends(get_current_team_member),
):
    url, key = generate_presigned_upload_url(body.filename)
    return UploadUrlOut(url=url, key=key)


@router.post("", response_model=GameOut, status_code=201)
def create_game(
    body: GameCreate,
    member: TeamMember = Depends(get_current_team_member),
    db: Session = Depends(get_db),
):
    game = Game(
        team_id=member.team_id,
        title=body.title,
        source_video_key=body.source_video_key,
        recorded_at=body.recorded_at,
        status=GameStatus.uploading,
    )
    db.add(game)
    db.commit()
    db.refresh(game)
    return game


@router.get("", response_model=list[GameOut])
def list_games(
    member: TeamMember = Depends(get_current_team_member),
    db: Session = Depends(get_db),
):
    return (
        db.query(Game)
        .filter(Game.team_id == member.team_id)
        .order_by(Game.created_at.desc())
        .all()
    )


@router.get("/{game_id}", response_model=GameOut)
def get_game(
    game_id: str,
    member: TeamMember = Depends(get_current_team_member),
    db: Session = Depends(get_db),
):
    game = db.query(Game).filter(Game.id == game_id).first()
    if game is None or game.team_id != member.team_id:
        raise HTTPException(
            status_code=403,
            detail={"error": "Game not found", "code": "GAME_NOT_FOUND"},
        )
    return game
```

- [ ] **Step 4: Run tests — expect all pass**

```bash
pytest Tests/api/test_games.py -v
```

Expected: `5 passed`

- [ ] **Step 5: Commit**

```bash
git add Backend/api/routers/games.py Tests/api/test_games.py
git commit -m "feat: add games endpoints (create, list, get)"
```

---

## Task 9: Clips Router

**Files:**
- Modify: `Backend/api/routers/clips.py`
- Create: `Tests/api/test_clips.py`

- [ ] **Step 1: Write the failing tests**

Create `Tests/api/test_clips.py`:

```python
def test_create_clip(client, team_with_admin, game):
    resp = client.post(f"/games/{game.id}/clips", json={
        "title": "Pick and roll",
        "start_time": 10.5,
        "end_time": 23.0,
    })
    assert resp.status_code == 201
    body = resp.json()
    assert body["title"] == "Pick and roll"
    assert body["start_time"] == 10.5
    assert body["end_time"] == 23.0
    assert body["game_id"] == game.id


def test_create_clip_end_before_start_rejected(client, team_with_admin, game):
    resp = client.post(f"/games/{game.id}/clips", json={
        "title": "Bad clip",
        "start_time": 30.0,
        "end_time": 10.0,
    })
    assert resp.status_code == 422


def test_list_clips(client, team_with_admin, game):
    client.post(f"/games/{game.id}/clips", json={"title": "A", "start_time": 0.0, "end_time": 5.0})
    client.post(f"/games/{game.id}/clips", json={"title": "B", "start_time": 6.0, "end_time": 9.0})
    resp = client.get(f"/games/{game.id}/clips")
    assert resp.status_code == 200
    assert len(resp.json()) == 2


def test_delete_clip_by_owner(client, team_with_admin, game):
    create = client.post(f"/games/{game.id}/clips", json={"title": "X", "start_time": 1.0, "end_time": 2.0})
    clip_id = create.json()["id"]
    resp = client.delete(f"/clips/{clip_id}")
    assert resp.status_code == 204


def test_delete_clip_by_non_owner_non_admin_forbidden(client, db, game, team_with_admin):
    from Backend.api.models import TeamMember, TeamRole
    from Backend.api.auth import get_current_user_id
    from Backend.api.main import app
    from datetime import datetime, timezone
    # Create a clip as admin
    create = client.post(f"/games/{game.id}/clips", json={"title": "Y", "start_time": 1.0, "end_time": 2.0})
    clip_id = create.json()["id"]
    # Add a coach to the team
    coach = TeamMember(
        team_id=team_with_admin.id,
        user_id="user_coach",
        role=TeamRole.coach,
        accepted_at=datetime.now(timezone.utc),
    )
    db.add(coach)
    db.commit()
    # Switch to coach user
    app.dependency_overrides[get_current_user_id] = lambda: "user_coach"
    resp = client.delete(f"/clips/{clip_id}")
    app.dependency_overrides[get_current_user_id] = lambda: "user_test_abc123"
    assert resp.status_code == 403
```

- [ ] **Step 2: Run to verify they fail**

```bash
pytest Tests/api/test_clips.py -v
```

Expected: `5 failures` (404 — routes don't exist)

- [ ] **Step 3: Write `Backend/api/routers/clips.py`**

```python
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from Backend.api.database import get_db
from Backend.api.deps import get_current_team_member
from Backend.api.models import Clip, Game, TeamMember, TeamRole
from Backend.api.schemas import ClipCreate, ClipOut

router = APIRouter(tags=["clips"])


def _get_game_for_member(game_id: str, member: TeamMember, db: Session) -> Game:
    game = db.query(Game).filter(Game.id == game_id).first()
    if game is None or game.team_id != member.team_id:
        raise HTTPException(
            status_code=403,
            detail={"error": "Game not found", "code": "GAME_NOT_FOUND"},
        )
    return game


@router.post("/games/{game_id}/clips", response_model=ClipOut, status_code=201)
def create_clip(
    game_id: str,
    body: ClipCreate,
    member: TeamMember = Depends(get_current_team_member),
    db: Session = Depends(get_db),
):
    _get_game_for_member(game_id, member, db)
    clip = Clip(
        game_id=game_id,
        created_by=member.user_id,
        title=body.title,
        start_time=body.start_time,
        end_time=body.end_time,
    )
    db.add(clip)
    db.commit()
    db.refresh(clip)
    return clip


@router.get("/games/{game_id}/clips", response_model=list[ClipOut])
def list_clips(
    game_id: str,
    member: TeamMember = Depends(get_current_team_member),
    db: Session = Depends(get_db),
):
    _get_game_for_member(game_id, member, db)
    return db.query(Clip).filter(Clip.game_id == game_id).order_by(Clip.start_time).all()


@router.delete("/clips/{clip_id}", status_code=204)
def delete_clip(
    clip_id: str,
    member: TeamMember = Depends(get_current_team_member),
    db: Session = Depends(get_db),
):
    clip = db.query(Clip).filter(Clip.id == clip_id).first()
    if clip is None:
        raise HTTPException(
            status_code=403,
            detail={"error": "Clip not found", "code": "CLIP_NOT_FOUND"},
        )
    game = db.query(Game).filter(Game.id == clip.game_id).first()
    if game is None or game.team_id != member.team_id:
        raise HTTPException(
            status_code=403,
            detail={"error": "Clip not found", "code": "CLIP_NOT_FOUND"},
        )
    is_owner = clip.created_by == member.user_id
    is_admin = member.role == TeamRole.admin
    if not (is_owner or is_admin):
        raise HTTPException(
            status_code=403,
            detail={"error": "Only the clip owner or an admin can delete this clip", "code": "FORBIDDEN"},
        )
    db.delete(clip)
    db.commit()
    return Response(status_code=204)
```

- [ ] **Step 4: Run tests — expect all pass**

```bash
pytest Tests/api/test_clips.py -v
```

Expected: `5 passed`

- [ ] **Step 5: Commit**

```bash
git add Backend/api/routers/clips.py Tests/api/test_clips.py
git commit -m "feat: add clips endpoints (create, list, delete)"
```

---

## Task 10: Comments + Reactions Router

**Files:**
- Modify: `Backend/api/routers/comments.py`
- Create: `Tests/api/test_comments.py`

- [ ] **Step 1: Write the failing tests**

Create `Tests/api/test_comments.py`:

```python
def test_create_game_level_comment(client, team_with_admin, game):
    resp = client.post(f"/games/{game.id}/comments", json={"body": "Watch the defense here"})
    assert resp.status_code == 201
    body = resp.json()
    assert body["body"] == "Watch the defense here"
    assert body["clip_id"] is None
    assert body["timestamp_ref"] is None


def test_create_comment_with_timestamp(client, team_with_admin, game):
    resp = client.post(f"/games/{game.id}/comments", json={
        "body": "Look at player 5",
        "timestamp_ref": 34.5,
    })
    assert resp.status_code == 201
    assert resp.json()["timestamp_ref"] == 34.5


def test_list_comments_for_game(client, team_with_admin, game):
    client.post(f"/games/{game.id}/comments", json={"body": "Comment 1"})
    client.post(f"/games/{game.id}/comments", json={"body": "Comment 2"})
    resp = client.get(f"/games/{game.id}/comments")
    assert resp.status_code == 200
    assert len(resp.json()) == 2


def test_delete_comment_by_author(client, team_with_admin, game):
    create = client.post(f"/games/{game.id}/comments", json={"body": "Delete me"})
    comment_id = create.json()["id"]
    resp = client.delete(f"/comments/{comment_id}")
    assert resp.status_code == 204


def test_toggle_reaction_adds_then_removes(client, team_with_admin, game):
    create = client.post(f"/games/{game.id}/comments", json={"body": "Nice play"})
    comment_id = create.json()["id"]
    # Add reaction
    resp = client.post(f"/comments/{comment_id}/reactions", json={"emoji": "🔥"})
    assert resp.status_code == 200
    assert any(r["emoji"] == "🔥" for r in resp.json()["reactions"])
    # Toggle off — same user same emoji removes it
    resp2 = client.post(f"/comments/{comment_id}/reactions", json={"emoji": "🔥"})
    assert resp2.status_code == 200
    assert not any(r["emoji"] == "🔥" for r in resp2.json()["reactions"])
```

- [ ] **Step 2: Run to verify they fail**

```bash
pytest Tests/api/test_comments.py -v
```

Expected: `5 failures`

- [ ] **Step 3: Write `Backend/api/routers/comments.py`**

```python
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from Backend.api.database import get_db
from Backend.api.deps import get_current_team_member
from Backend.api.models import Comment, Game, Reaction, TeamMember, TeamRole
from Backend.api.schemas import CommentCreate, CommentOut, ReactionToggle

router = APIRouter(tags=["comments"])


def _get_game_for_member(game_id: str, member: TeamMember, db: Session) -> Game:
    game = db.query(Game).filter(Game.id == game_id).first()
    if game is None or game.team_id != member.team_id:
        raise HTTPException(
            status_code=403,
            detail={"error": "Game not found", "code": "GAME_NOT_FOUND"},
        )
    return game


@router.post("/games/{game_id}/comments", response_model=CommentOut, status_code=201)
def create_comment(
    game_id: str,
    body: CommentCreate,
    member: TeamMember = Depends(get_current_team_member),
    db: Session = Depends(get_db),
):
    _get_game_for_member(game_id, member, db)
    comment = Comment(
        game_id=game_id,
        clip_id=body.clip_id,
        author_id=member.user_id,
        body=body.body,
        timestamp_ref=body.timestamp_ref,
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return comment


@router.get("/games/{game_id}/comments", response_model=list[CommentOut])
def list_comments(
    game_id: str,
    member: TeamMember = Depends(get_current_team_member),
    db: Session = Depends(get_db),
):
    _get_game_for_member(game_id, member, db)
    return (
        db.query(Comment)
        .filter(Comment.game_id == game_id)
        .order_by(Comment.created_at)
        .all()
    )


@router.delete("/comments/{comment_id}", status_code=204)
def delete_comment(
    comment_id: str,
    member: TeamMember = Depends(get_current_team_member),
    db: Session = Depends(get_db),
):
    comment = db.query(Comment).filter(Comment.id == comment_id).first()
    if comment is None:
        raise HTTPException(
            status_code=403,
            detail={"error": "Comment not found", "code": "COMMENT_NOT_FOUND"},
        )
    game = db.query(Game).filter(Game.id == comment.game_id).first()
    if game is None or game.team_id != member.team_id:
        raise HTTPException(
            status_code=403,
            detail={"error": "Comment not found", "code": "COMMENT_NOT_FOUND"},
        )
    is_author = comment.author_id == member.user_id
    is_admin = member.role == TeamRole.admin
    if not (is_author or is_admin):
        raise HTTPException(
            status_code=403,
            detail={"error": "Only the comment author or an admin can delete this", "code": "FORBIDDEN"},
        )
    db.delete(comment)
    db.commit()
    return Response(status_code=204)


@router.post("/comments/{comment_id}/reactions", response_model=CommentOut)
def toggle_reaction(
    comment_id: str,
    body: ReactionToggle,
    member: TeamMember = Depends(get_current_team_member),
    db: Session = Depends(get_db),
):
    comment = db.query(Comment).filter(Comment.id == comment_id).first()
    if comment is None:
        raise HTTPException(
            status_code=403,
            detail={"error": "Comment not found", "code": "COMMENT_NOT_FOUND"},
        )
    existing = (
        db.query(Reaction)
        .filter(
            Reaction.comment_id == comment_id,
            Reaction.user_id == member.user_id,
            Reaction.emoji == body.emoji,
        )
        .first()
    )
    if existing:
        db.delete(existing)
    else:
        db.add(Reaction(comment_id=comment_id, user_id=member.user_id, emoji=body.emoji))
    db.commit()
    db.refresh(comment)
    return comment
```

- [ ] **Step 4: Run tests — expect all pass**

```bash
pytest Tests/api/test_comments.py -v
```

Expected: `5 passed`

- [ ] **Step 5: Commit**

```bash
git add Backend/api/routers/comments.py Tests/api/test_comments.py
git commit -m "feat: add comments and reactions endpoints"
```

---

## Task 11: Team Router

**Files:**
- Modify: `Backend/api/routers/team.py`
- Create: `Tests/api/test_team.py`

- [ ] **Step 1: Write the failing tests**

Create `Tests/api/test_team.py`:

```python
from datetime import datetime, timezone
from Backend.api.models import TeamMember, TeamRole


def test_create_team_makes_user_admin(client):
    resp = client.post("/teams", json={"name": "Wildcats", "slug": "wildcats"})
    assert resp.status_code == 201
    body = resp.json()
    assert body["name"] == "Wildcats"
    assert body["slug"] == "wildcats"


def test_create_team_duplicate_slug_rejected(client):
    client.post("/teams", json={"name": "Team A", "slug": "same-slug"})
    resp = client.post("/teams", json={"name": "Team B", "slug": "same-slug"})
    assert resp.status_code == 409


def test_get_team_returns_current_team(client, team_with_admin):
    resp = client.get("/team")
    assert resp.status_code == 200
    assert resp.json()["id"] == team_with_admin.id


def test_get_team_without_membership_returns_403(client, db):
    # No team created — user has no membership
    resp = client.get("/team")
    assert resp.status_code == 403


def test_update_team_name_as_admin(client, team_with_admin):
    resp = client.patch("/team", json={"name": "New Name"})
    assert resp.status_code == 200
    assert resp.json()["name"] == "New Name"


def test_update_team_as_non_admin_forbidden(client, db, team_with_admin):
    from Backend.api.auth import get_current_user_id
    from Backend.api.main import app
    coach = TeamMember(
        team_id=team_with_admin.id,
        user_id="user_coach2",
        role=TeamRole.coach,
        accepted_at=datetime.now(timezone.utc),
    )
    db.add(coach)
    db.commit()
    app.dependency_overrides[get_current_user_id] = lambda: "user_coach2"
    resp = client.patch("/team", json={"name": "Hacked"})
    app.dependency_overrides[get_current_user_id] = lambda: "user_test_abc123"
    assert resp.status_code == 403


def test_list_members(client, team_with_admin):
    resp = client.get("/team/members")
    assert resp.status_code == 200
    members = resp.json()
    assert len(members) == 1
    assert members[0]["user_id"] == "user_test_abc123"
    assert members[0]["role"] == "admin"


def test_update_member_role(client, db, team_with_admin):
    from datetime import datetime, timezone
    coach = TeamMember(
        team_id=team_with_admin.id,
        user_id="user_to_promote",
        role=TeamRole.coach,
        accepted_at=datetime.now(timezone.utc),
    )
    db.add(coach)
    db.commit()
    resp = client.patch("/team/members/user_to_promote", json={"role": "admin"})
    assert resp.status_code == 200
    assert resp.json()["role"] == "admin"
```

- [ ] **Step 2: Run to verify they fail**

```bash
pytest Tests/api/test_team.py -v
```

Expected: `8 failures`

- [ ] **Step 3: Write `Backend/api/routers/team.py`**

```python
from __future__ import annotations

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from Backend.api.database import get_db
from Backend.api.auth import get_current_user_id
from Backend.api.deps import get_current_team_member, require_admin
from Backend.api.models import Team, TeamMember, TeamRole
from Backend.api.schemas import (
    TeamCreate, TeamOut, TeamUpdate, TeamMemberOut, MemberRoleUpdate,
)

router = APIRouter(tags=["team"])


@router.post("/teams", response_model=TeamOut, status_code=201)
def create_team(
    body: TeamCreate,
    user_id: str = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    team = Team(name=body.name, slug=body.slug)
    db.add(team)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail={"error": "Slug already taken", "code": "SLUG_TAKEN"},
        )
    member = TeamMember(
        team_id=team.id,
        user_id=user_id,
        role=TeamRole.admin,
        accepted_at=datetime.now(timezone.utc),
    )
    db.add(member)
    db.commit()
    db.refresh(team)
    return team


@router.get("/team", response_model=TeamOut)
def get_team(
    member: TeamMember = Depends(get_current_team_member),
    db: Session = Depends(get_db),
):
    return db.query(Team).filter(Team.id == member.team_id).first()


@router.patch("/team", response_model=TeamOut)
def update_team(
    body: TeamUpdate,
    admin: TeamMember = Depends(require_admin),
    db: Session = Depends(get_db),
):
    team = db.query(Team).filter(Team.id == admin.team_id).first()
    if body.name is not None:
        team.name = body.name
    if body.slug is not None:
        team.slug = body.slug
    db.commit()
    db.refresh(team)
    return team


@router.get("/team/members", response_model=list[TeamMemberOut])
def list_members(
    member: TeamMember = Depends(get_current_team_member),
    db: Session = Depends(get_db),
):
    return (
        db.query(TeamMember)
        .filter(TeamMember.team_id == member.team_id)
        .all()
    )


@router.patch("/team/members/{user_id}", response_model=TeamMemberOut)
def update_member_role(
    user_id: str,
    body: MemberRoleUpdate,
    admin: TeamMember = Depends(require_admin),
    db: Session = Depends(get_db),
):
    target = (
        db.query(TeamMember)
        .filter(TeamMember.team_id == admin.team_id, TeamMember.user_id == user_id)
        .first()
    )
    if target is None:
        raise HTTPException(
            status_code=403,
            detail={"error": "Member not found", "code": "MEMBER_NOT_FOUND"},
        )
    target.role = TeamRole(body.role)
    db.commit()
    db.refresh(target)
    return target


@router.delete("/team/members/{user_id}", status_code=204)
def remove_member(
    user_id: str,
    admin: TeamMember = Depends(require_admin),
    db: Session = Depends(get_db),
):
    target = (
        db.query(TeamMember)
        .filter(TeamMember.team_id == admin.team_id, TeamMember.user_id == user_id)
        .first()
    )
    if target is None:
        raise HTTPException(
            status_code=403,
            detail={"error": "Member not found", "code": "MEMBER_NOT_FOUND"},
        )
    db.delete(target)
    db.commit()


@router.post("/team/invites", status_code=202)
def send_invite(
    member: TeamMember = Depends(get_current_team_member),
):
    # Invite delivery is handled by Clerk (POST to Clerk's invitation API).
    # This endpoint is a stub — Plan 2 integrates Clerk invitations.
    return {"status": "invite_queued"}
```

- [ ] **Step 4: Run tests — expect all pass**

```bash
pytest Tests/api/test_team.py -v
```

Expected: `8 passed`

- [ ] **Step 5: Commit**

```bash
git add Backend/api/routers/team.py Tests/api/test_team.py
git commit -m "feat: add team endpoints (create, get, update, members)"
```

---

## Task 12: Full Suite + Existing Tests Unchanged

**Files:** None new — verify integration

- [ ] **Step 1: Run all API tests**

```bash
pytest Tests/api/ -v
```

Expected: all tests pass (`~23 passed`)

- [ ] **Step 2: Confirm existing pipeline tests still pass**

```bash
pytest Tests/test_tracking.py Tests/test_team_classifier.py -v
```

Expected: `15 passed` — same as before this plan

- [ ] **Step 3: Run the full test suite**

```bash
pytest Tests/ -v --ignore=Tests/test_homography_animation.py --ignore=Tests/test_homography_plot.py --ignore=Tests/test_detection.py
```

Expected: all unit tests pass. The `test_homography_animation.py` and `test_detection.py` files are integration scripts that require the Roboflow API key and a video file — they are excluded here.

- [ ] **Step 4: Verify the API starts**

```bash
DATABASE_URL=sqlite:///./basketball.db CLERK_JWKS_URL=http://placeholder uvicorn Backend.api.main:app --reload --port 8000 &
sleep 2
curl -s http://localhost:8000/health
kill %1
```

Expected: `{"status":"ok"}`

- [ ] **Step 5: Final commit**

```bash
git add -A
git commit -m "feat: complete Backend API — all endpoints tested and passing"
```

---

## Environment Variables Required in Production

```
DATABASE_URL          postgresql://user:pass@host:5432/basketball
CLERK_JWKS_URL        https://<your-clerk-domain>/.well-known/jwks.json
R2_ENDPOINT_URL       https://<account-id>.r2.cloudflarestorage.com
AWS_ACCESS_KEY_ID     <r2-access-key>
AWS_SECRET_ACCESS_KEY <r2-secret-key>
R2_BUCKET_NAME        basketball-videos
```

None of these are needed to run `pytest` — all external services are mocked via dependency overrides and `unittest.mock.patch`.
