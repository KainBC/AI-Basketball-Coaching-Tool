from __future__ import annotations

import os
import tempfile

from Backend.worker.celery_app import celery_app
from Backend.worker.r2_transfer import download_from_r2, upload_to_r2
from Backend.worker.pipeline import run_pipeline, extract_frame
from Backend.api.database import SessionLocal
from Backend.api.models import Game, GameStatus


def _should_write_progress(fraction: float, last_written: float, step: float = 0.01) -> bool:
    """Write progress only on completion or after a >= step increase."""
    return fraction >= 1.0 or (fraction - last_written) >= step


@celery_app.task(name="worker.process_game")
def process_game(game_id: str) -> None:
    """Download, process, and upload a basketball game video."""
    db = SessionLocal()
    input_path: str | None = None
    output_path: str | None = None
    thumbnail_path: str | None = None

    try:
        game = db.query(Game).filter(Game.id == game_id).first()
        if game is None:
            return

        game.status = GameStatus.processing
        game.progress = 0.0
        db.commit()

        # Download source video from R2
        _, ext = os.path.splitext(game.source_video_key)
        suffix = ext if ext else ".mov"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
            input_path = f.name
        download_from_r2(game.source_video_key, input_path)

        # Best-effort thumbnail from a source frame (never fails the job)
        thumbnail_key: str | None = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tf:
                thumbnail_path = tf.name
            if extract_frame(input_path, thumbnail_path):
                thumbnail_key = f"thumbnails/{game_id}.jpg"
                upload_to_r2(thumbnail_path, thumbnail_key)
        except Exception:
            thumbnail_key = None

        # Process (report progress into the DB, throttled to >= 1% steps)
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as f:
            output_path = f.name

        last = {"v": -1.0}

        def on_progress(fraction: float) -> None:
            if not _should_write_progress(fraction, last["v"]):
                return
            last["v"] = fraction
            g = db.query(Game).filter(Game.id == game_id).first()
            if g is not None:
                g.progress = fraction
                db.commit()

        run_pipeline(input_path, output_path, progress_callback=on_progress)

        # Upload output
        output_key = f"outputs/{game_id}/animation.mp4"
        upload_to_r2(output_path, output_key)

        # Mark ready
        game = db.query(Game).filter(Game.id == game_id).first()
        game.output_video_key = output_key
        if thumbnail_key:
            game.thumbnail_key = thumbnail_key
        game.progress = 1.0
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
        for path in filter(None, [input_path, output_path, thumbnail_path]):
            try:
                os.unlink(path)
            except OSError:
                pass
