def test_create_clip(client, team_with_admin, game):
    resp = client.post(f"/games/{game.id}/clips", json={
        "title": "Pick and roll",
        "start_time": 10.5,
        "end_time": 23.0,
    })
    assert resp.status_code == 201
    body = resp.json()
    assert body["title"] == "Pick and roll"
    assert body["start_time"] == 10.5
    assert body["end_time"] == 23.0
    assert body["game_id"] == game.id


def test_create_clip_end_before_start_rejected(client, team_with_admin, game):
    resp = client.post(f"/games/{game.id}/clips", json={
        "title": "Bad clip",
        "start_time": 30.0,
        "end_time": 10.0,
    })
    assert resp.status_code == 422


def test_list_clips(client, team_with_admin, game):
    client.post(f"/games/{game.id}/clips", json={"title": "A", "start_time": 0.0, "end_time": 5.0})
    client.post(f"/games/{game.id}/clips", json={"title": "B", "start_time": 6.0, "end_time": 9.0})
    resp = client.get(f"/games/{game.id}/clips")
    assert resp.status_code == 200
    assert len(resp.json()) == 2


def test_delete_clip_by_owner(client, team_with_admin, game):
    create = client.post(f"/games/{game.id}/clips", json={"title": "X", "start_time": 1.0, "end_time": 2.0})
    clip_id = create.json()["id"]
    resp = client.delete(f"/clips/{clip_id}")
    assert resp.status_code == 204


def test_delete_clip_by_non_owner_non_admin_forbidden(client, db, game, team_with_admin):
    from Backend.api.models import TeamMember, TeamRole
    from Backend.api.auth import get_current_user_id
    from Backend.api.main import app
    from datetime import datetime, timezone
    # Create a clip as admin
    create = client.post(f"/games/{game.id}/clips", json={"title": "Y", "start_time": 1.0, "end_time": 2.0})
    clip_id = create.json()["id"]
    # Add a coach to the team
    coach = TeamMember(
        team_id=team_with_admin.id,
        user_id="user_coach",
        role=TeamRole.coach,
        accepted_at=datetime.now(timezone.utc),
    )
    db.add(coach)
    db.commit()
    # Switch to coach user
    app.dependency_overrides[get_current_user_id] = lambda: "user_coach"
    resp = client.delete(f"/clips/{clip_id}")
    app.dependency_overrides[get_current_user_id] = lambda: "user_test_abc123"
    assert resp.status_code == 403
