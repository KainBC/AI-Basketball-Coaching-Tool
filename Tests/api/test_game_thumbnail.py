import os
os.environ.setdefault("R2_BUCKET_NAME", "test-bucket")
os.environ.setdefault("R2_ENDPOINT_URL", "https://placeholder.r2.dev")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "x")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "x")

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from Backend.api.database import Base
from Backend.api.models import Game, GameStatus, Team
from Backend.api.schemas import GameOut

engine = create_engine("sqlite:///./test_thumb.db", connect_args={"check_same_thread": False})
Session = sessionmaker(bind=engine)


def test_game_persists_thumbnail_key():
    Base.metadata.drop_all(bind=engine); Base.metadata.create_all(bind=engine)
    db = Session()
    t = Team(name="T", slug="t-thumb"); db.add(t); db.flush()
    g = Game(team_id=t.id, title="G", status=GameStatus.ready, thumbnail_key="thumbnails/g.jpg")
    db.add(g); db.commit(); db.refresh(g)
    assert g.thumbnail_key == "thumbnails/g.jpg"
    out = GameOut.model_validate(g)
    assert out.thumbnail_url is None  # transient attr not set → default
    db.close()
