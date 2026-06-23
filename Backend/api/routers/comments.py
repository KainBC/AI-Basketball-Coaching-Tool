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
    game = db.query(Game).filter(Game.id == comment.game_id).first()
    if game is None or game.team_id != member.team_id:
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
