import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient
from unittest.mock import patch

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


@pytest.fixture(autouse=True)
def mock_ws_verify_token():
    with patch("Backend.api.routers.games.verify_token", return_value=TEST_USER_ID):
        yield


@pytest.fixture(autouse=True)
def mock_process_game():
    with patch("Backend.api.routers.games.process_game") as mock:
        yield mock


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
