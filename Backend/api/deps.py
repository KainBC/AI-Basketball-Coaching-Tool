from __future__ import annotations

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session
from Backend.api.database import get_db
from Backend.api.auth import get_current_user_id
from Backend.api.models import TeamMember, TeamRole


def get_current_team_member(
    user_id: str = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> TeamMember:
    member = (
        db.query(TeamMember)
        .filter(TeamMember.user_id == user_id, TeamMember.accepted_at.isnot(None))
        .first()
    )
    if member is None:
        raise HTTPException(
            status_code=403,
            detail={"error": "Not a member of any team", "code": "NOT_A_MEMBER"},
        )
    return member


def require_admin(
    member: TeamMember = Depends(get_current_team_member),
) -> TeamMember:
    if member.role != TeamRole.admin:
        raise HTTPException(
            status_code=403,
            detail={"error": "Admin access required", "code": "ADMIN_REQUIRED"},
        )
    return member
