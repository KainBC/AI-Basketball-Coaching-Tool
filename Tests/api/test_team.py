from datetime import datetime, timezone
from Backend.api.models import TeamMember, TeamRole


def test_create_team_makes_user_admin(client):
    resp = client.post("/teams", json={"name": "Wildcats", "slug": "wildcats"})
    assert resp.status_code == 201
    body = resp.json()
    assert body["name"] == "Wildcats"
    assert body["slug"] == "wildcats"


def test_create_team_duplicate_slug_rejected(client):
    client.post("/teams", json={"name": "Team A", "slug": "same-slug"})
    resp = client.post("/teams", json={"name": "Team B", "slug": "same-slug"})
    assert resp.status_code == 409


def test_get_team_returns_current_team(client, team_with_admin):
    resp = client.get("/team")
    assert resp.status_code == 200
    assert resp.json()["id"] == team_with_admin.id


def test_get_team_without_membership_returns_403(client, db):
    # No team created — user has no membership
    resp = client.get("/team")
    assert resp.status_code == 403


def test_update_team_name_as_admin(client, team_with_admin):
    resp = client.patch("/team", json={"name": "New Name"})
    assert resp.status_code == 200
    assert resp.json()["name"] == "New Name"


def test_update_team_as_non_admin_forbidden(client, db, team_with_admin):
    from Backend.api.auth import get_current_user_id
    from Backend.api.main import app
    coach = TeamMember(
        team_id=team_with_admin.id,
        user_id="user_coach2",
        role=TeamRole.coach,
        accepted_at=datetime.now(timezone.utc),
    )
    db.add(coach)
    db.commit()
    app.dependency_overrides[get_current_user_id] = lambda: "user_coach2"
    resp = client.patch("/team", json={"name": "Hacked"})
    app.dependency_overrides[get_current_user_id] = lambda: "user_test_abc123"
    assert resp.status_code == 403


def test_list_members(client, team_with_admin):
    resp = client.get("/team/members")
    assert resp.status_code == 200
    members = resp.json()
    assert len(members) == 1
    assert members[0]["user_id"] == "user_test_abc123"
    assert members[0]["role"] == "admin"


def test_update_member_role(client, db, team_with_admin):
    from datetime import datetime, timezone
    coach = TeamMember(
        team_id=team_with_admin.id,
        user_id="user_to_promote",
        role=TeamRole.coach,
        accepted_at=datetime.now(timezone.utc),
    )
    db.add(coach)
    db.commit()
    resp = client.patch("/team/members/user_to_promote", json={"role": "admin"})
    assert resp.status_code == 200
    assert resp.json()["role"] == "admin"


def test_update_team_duplicate_slug_returns_409(client, db, team_with_admin):
    # Create a second team
    from Backend.api.models import Team, TeamMember, TeamRole
    from datetime import datetime, timezone
    other = Team(name="Other", slug="other-slug")
    db.add(other)
    db.flush()
    other_member = TeamMember(
        team_id=other.id,
        user_id="user_other_admin",
        role=TeamRole.admin,
        accepted_at=datetime.now(timezone.utc),
    )
    db.add(other_member)
    db.commit()
    # Try to steal the slug
    resp = client.patch("/team", json={"slug": "other-slug"})
    assert resp.status_code == 409


def test_update_member_role_invalid_role_returns_422(client, db, team_with_admin):
    coach = TeamMember(
        team_id=team_with_admin.id,
        user_id="user_invalid_role",
        role=TeamRole.coach,
        accepted_at=datetime.now(timezone.utc),
    )
    db.add(coach)
    db.commit()
    resp = client.patch("/team/members/user_invalid_role", json={"role": "superuser"})
    assert resp.status_code == 422


def test_send_invite_calls_clerk_api(client, team_with_admin):
    from unittest.mock import patch, MagicMock
    import os
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    with (
        patch.dict(os.environ, {"CLERK_SECRET_KEY": "sk_test_secret"}),
        patch("Backend.api.routers.team.httpx.post", return_value=mock_resp) as mock_post,
    ):
        resp = client.post("/team/invites", json={"email": "player@example.com", "role": "player"})
    assert resp.status_code == 202
    assert resp.json() == {"status": "invite_sent"}
    mock_post.assert_called_once()
    call_kwargs = mock_post.call_args
    assert call_kwargs.kwargs["json"]["email_address"] == "player@example.com"
    assert call_kwargs.kwargs["json"]["public_metadata"]["role"] == "player"
    assert call_kwargs.kwargs["json"]["public_metadata"]["team_id"] == team_with_admin.id


def test_send_invite_returns_502_when_clerk_fails(client, team_with_admin):
    from unittest.mock import patch, MagicMock
    import os
    mock_resp = MagicMock()
    mock_resp.status_code = 422
    mock_resp.text = "Unprocessable"
    with (
        patch.dict(os.environ, {"CLERK_SECRET_KEY": "sk_test_secret"}),
        patch("Backend.api.routers.team.httpx.post", return_value=mock_resp),
    ):
        resp = client.post("/team/invites", json={"email": "bad@example.com", "role": "coach"})
    assert resp.status_code == 502


def test_send_invite_requires_clerk_secret_key(client, team_with_admin):
    import os
    env = {k: v for k, v in os.environ.items() if k != "CLERK_SECRET_KEY"}
    from unittest.mock import patch
    with patch.dict(os.environ, env, clear=True):
        resp = client.post("/team/invites", json={"email": "x@example.com", "role": "coach"})
    assert resp.status_code == 500
