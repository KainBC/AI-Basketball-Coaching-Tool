from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from Backend.api.deps import get_current_team_member
from Backend.api.models import TeamMember
from Backend.api.schemas import UploadUrlOut
from Backend.api.r2 import generate_presigned_upload_url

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
