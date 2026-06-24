from __future__ import annotations

import os
import tempfile

from Backend.worker.celery_app import celery_app
from Backend.worker.r2_transfer import download_from_r2, upload_to_r2
from Backend.worker.pipeline import run_pipeline
from Backend.api.database import SessionLocal
from Backend.api.models import Game, GameStatus


@celery_app.task(name="worker.process_game")
def process_game(game_id: str) -> None:
    """Download, process, and upload a basketball game video."""
    db = SessionLocal()
    input_path: str | None = None
    output_path: str | None = None

    try:
        game = db.query(Game).filter(Game.id == game_id).first()
        if game is None:
            return

        game.status = GameStatus.processing
        db.commit()

        # Download source video from R2
        suffix = "." + game.source_video_key.rsplit(".", 1)[-1] if "." in game.source_video_key else ".mov"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
            input_path = f.name
        download_from_r2(game.source_video_key, input_path)

        # Process
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as f:
            output_path = f.name
        run_pipeline(input_path, output_path)

        # Upload output
        output_key = f"outputs/{game_id}/animation.mp4"
        upload_to_r2(output_path, output_key)

        # Mark ready
        game = db.query(Game).filter(Game.id == game_id).first()
        game.output_video_key = output_key
        game.status = GameStatus.ready
        db.commit()

    except Exception as exc:
        game = db.query(Game).filter(Game.id == game_id).first()
        if game is not None:
            game.status = GameStatus.failed
            game.error_message = str(exc)
            db.commit()
        raise

    finally:
        db.close()
        for path in filter(None, [input_path, output_path]):
            try:
                os.unlink(path)
            except OSError:
                pass
