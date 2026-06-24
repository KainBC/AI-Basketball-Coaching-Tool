from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from Backend.api.database import get_db
from Backend.api.deps import get_current_team_member
from Backend.api.models import Game, GameStatus, TeamMember
from Backend.api.schemas import GameCreate, GameOut, UploadUrlOut
from Backend.api.r2 import generate_presigned_upload_url
from Backend.worker.tasks import process_game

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
    process_game.delay(str(game.id))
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
