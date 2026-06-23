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
