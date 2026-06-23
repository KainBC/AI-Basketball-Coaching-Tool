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
