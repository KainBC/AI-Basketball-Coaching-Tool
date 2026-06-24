from __future__ import annotations

import os
import httpx
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from Backend.api.database import get_db
from Backend.api.auth import get_current_user_id
from Backend.api.deps import get_current_team_member, require_admin
from Backend.api.models import Team, TeamMember, TeamRole
from Backend.api.schemas import (
    TeamCreate, TeamOut, TeamUpdate, TeamMemberOut, MemberRoleUpdate, InviteCreate,
)

router = APIRouter(tags=["team"])


@router.post("/teams", response_model=TeamOut, status_code=201)
def create_team(
    body: TeamCreate,
    user_id: str = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    team = Team(name=body.name, slug=body.slug)
    db.add(team)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail={"error": "Slug already taken", "code": "SLUG_TAKEN"},
        )
    member = TeamMember(
        team_id=team.id,
        user_id=user_id,
        role=TeamRole.admin,
        accepted_at=datetime.now(timezone.utc),
    )
    db.add(member)
    db.commit()
    db.refresh(team)
    return team


@router.get("/team", response_model=TeamOut)
def get_team(
    member: TeamMember = Depends(get_current_team_member),
    db: Session = Depends(get_db),
):
    return db.query(Team).filter(Team.id == member.team_id).first()


@router.patch("/team", response_model=TeamOut)
def update_team(
    body: TeamUpdate,
    admin: TeamMember = Depends(require_admin),
    db: Session = Depends(get_db),
):
    team = db.query(Team).filter(Team.id == admin.team_id).first()
    if body.name is not None:
        team.name = body.name
    if body.slug is not None:
        team.slug = body.slug
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail={"error": "Slug already taken", "code": "SLUG_TAKEN"},
        )
    db.refresh(team)
    return team


@router.get("/team/members", response_model=list[TeamMemberOut])
def list_members(
    member: TeamMember = Depends(get_current_team_member),
    db: Session = Depends(get_db),
):
    return (
        db.query(TeamMember)
        .filter(
            TeamMember.team_id == member.team_id,
            TeamMember.accepted_at.isnot(None),
        )
        .all()
    )


@router.patch("/team/members/{user_id}", response_model=TeamMemberOut)
def update_member_role(
    user_id: str,
    body: MemberRoleUpdate,
    admin: TeamMember = Depends(require_admin),
    db: Session = Depends(get_db),
):
    target = (
        db.query(TeamMember)
        .filter(TeamMember.team_id == admin.team_id, TeamMember.user_id == user_id)
        .first()
    )
    if target is None:
        raise HTTPException(
            status_code=403,
            detail={"error": "Member not found", "code": "MEMBER_NOT_FOUND"},
        )
    target.role = TeamRole(body.role)
    db.commit()
    db.refresh(target)
    return target


@router.delete("/team/members/{user_id}", status_code=204)
def remove_member(
    user_id: str,
    admin: TeamMember = Depends(require_admin),
    db: Session = Depends(get_db),
):
    target = (
        db.query(TeamMember)
        .filter(TeamMember.team_id == admin.team_id, TeamMember.user_id == user_id)
        .first()
    )
    if target is None:
        raise HTTPException(
            status_code=403,
            detail={"error": "Member not found", "code": "MEMBER_NOT_FOUND"},
        )
    db.delete(target)
    db.commit()


@router.post("/team/invites", status_code=202)
def send_invite(
    body: InviteCreate,
    member: TeamMember = Depends(get_current_team_member),
):
    secret_key = os.environ.get("CLERK_SECRET_KEY")
    if not secret_key:
        raise HTTPException(
            status_code=500,
            detail={"error": "Clerk secret key not configured", "code": "CLERK_NOT_CONFIGURED"},
        )
    resp = httpx.post(
        "https://api.clerk.com/v1/invitations",
        headers={"Authorization": f"Bearer {secret_key}"},
        json={
            "email_address": body.email,
            "public_metadata": {"team_id": member.team_id, "role": body.role},
        },
        timeout=10.0,
    )
    if resp.status_code not in (200, 201):
        raise HTTPException(
            status_code=502,
            detail={"error": "Failed to send invitation", "code": "INVITE_FAILED"},
        )
    return {"status": "invite_sent"}
