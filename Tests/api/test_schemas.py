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
