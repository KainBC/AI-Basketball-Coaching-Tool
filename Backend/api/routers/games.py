from __future__ import annotations

import asyncio
import os

from fastapi import APIRouter, Depends, HTTPException, Response, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from sqlalchemy.orm import Session

from Backend.api.auth import verify_token
from Backend.api.database import get_db
from Backend.api.deps import get_current_team_member, require_admin
from Backend.api.models import Game, GameStatus, TeamMember
from Backend.api.schemas import GameCreate, GameOut, UploadUrlOut
from Backend.api.r2 import generate_presigned_upload_url, generate_presigned_get_url, delete_from_r2
from Backend.worker.tasks import process_game

def _r2_client():
    import boto3
    from botocore.config import Config
    return boto3.client(
        "s3",
        endpoint_url=os.environ["R2_ENDPOINT_URL"],
        aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
        config=Config(signature_version="s3v4"),
    )


router = APIRouter(prefix="/games", tags=["games"])


def _with_thumbnail_url(game: Game) -> Game:
    game.thumbnail_url = (
        generate_presigned_get_url(game.thumbnail_key) if game.thumbnail_key else None
    )
    return game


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
    games = (
        db.query(Game)
        .filter(Game.team_id == member.team_id)
        .order_by(Game.created_at.desc())
        .all()
    )
    return [_with_thumbnail_url(g) for g in games]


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
    return _with_thumbnail_url(game)


@router.delete("/{game_id}", status_code=204)
def delete_game(
    game_id: str,
    admin: TeamMember = Depends(require_admin),
    db: Session = Depends(get_db),
):
    game = db.query(Game).filter(Game.id == game_id).first()
    if game is None or game.team_id != admin.team_id:
        raise HTTPException(
            status_code=403,
            detail={"error": "Game not found", "code": "GAME_NOT_FOUND"},
        )
    # Best-effort R2 cleanup — never fail the delete on a storage error.
    for key in (game.source_video_key, game.output_video_key):
        if key:
            try:
                delete_from_r2(key)
            except Exception:
                pass
    db.delete(game)  # cascades clips + comments
    db.commit()
    return Response(status_code=204)


@router.websocket("/{game_id}/status")
async def game_status_ws(
    websocket: WebSocket,
    game_id: str,
    token: str = "",
    db: Session = Depends(get_db),
):
    """Stream game processing status. Requires ?token=<clerk_jwt> query param."""
    # Auth: verify JWT and team membership
    try:
        user_id = verify_token(token)
    except Exception:
        await websocket.close(code=4403)
        return

    member = (
        db.query(TeamMember)
        .filter(TeamMember.user_id == user_id, TeamMember.accepted_at.isnot(None))
        .first()
    )
    if member is None:
        await websocket.close(code=4403)
        return

    # Verify game belongs to member's team
    initial_game = db.query(Game).filter(Game.id == game_id).first()
    if initial_game is None or initial_game.team_id != member.team_id:
        await websocket.close(code=4403)
        return

    await websocket.accept()
    last_status: str | None = None
    try:
        while True:
            db.expire_all()
            game = db.query(Game).filter(Game.id == game_id).first()
            if game is None:
                await websocket.send_json({"type": "error", "message": "Game not found"})
                break

            current = str(game.status)
            if current != last_status:
                last_status = current
                if game.status == GameStatus.failed:
                    await websocket.send_json({
                        "type": "job_failed",
                        "error": game.error_message or "Unknown error",
                    })
                    break
                elif game.status == GameStatus.ready:
                    await websocket.send_json({
                        "type": "job_complete",
                        "output_video_key": game.output_video_key,
                    })
                    break
                else:
                    await websocket.send_json({
                        "type": "job_progress",
                        "status": current,
                    })

            await asyncio.sleep(2)
    except WebSocketDisconnect:
        pass


@router.get("/{game_id}/playback-url")
def get_playback_url(
    game_id: str,
    member: TeamMember = Depends(get_current_team_member),
    db: Session = Depends(get_db),
):
    """Return presigned R2 GET URLs for both video streams."""
    game = db.query(Game).filter(Game.id == game_id).first()
    if game is None or game.team_id != member.team_id:
        raise HTTPException(
            status_code=403,
            detail={"error": "Game not found", "code": "GAME_NOT_FOUND"},
        )
    if game.output_video_key is None:
        raise HTTPException(
            status_code=400,
            detail={"error": "No output video yet", "code": "NOT_READY"},
        )
    bucket = os.environ["R2_BUCKET_NAME"]
    client = _r2_client()

    def signed(key: str) -> str:
        return client.generate_presigned_url(
            "get_object",
            Params={"Bucket": bucket, "Key": key},
            ExpiresIn=3600,
        )

    return {
        "source_url": signed(game.source_video_key) if game.source_video_key else None,
        "output_url": signed(game.output_video_key),
    }
