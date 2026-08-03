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

engine = create_engine("sqlite:///./test_progress.db", connect_args={"check_same_thread": False})
Session = sessionmaker(bind=engine)


def _fresh():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


def test_game_persists_progress():
    _fresh()
    db = Session()
    team = Team(name="T", slug="t-progress")
    db.add(team); db.flush()
    g = Game(team_id=team.id, title="G", status=GameStatus.processing, progress=0.5)
    db.add(g); db.commit(); db.refresh(g)
    gid = g.id
    db.close()

    db2 = Session()
    got = db2.query(Game).filter(Game.id == gid).first()
    assert got.progress == 0.5
    db2.close()


def test_gameout_serializes_progress():
    _fresh()
    db = Session()
    team = Team(name="T", slug="t-progress2")
    db.add(team); db.flush()
    g = Game(team_id=team.id, title="G", status=GameStatus.ready, progress=1.0)
    db.add(g); db.commit(); db.refresh(g)
    out = GameOut.model_validate(g)
    assert out.progress == 1.0
    db.close()
