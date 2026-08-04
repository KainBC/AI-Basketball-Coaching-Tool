from datetime import datetime, timezone
from unittest.mock import patch

from Backend.api.models import Game, GameStatus, Clip, Comment, Team, TeamMember, TeamRole

TEST_USER_ID = "user_test_abc123"


def _make_game(db, team_id, **kw):
    g = Game(team_id=team_id, title="G", status=GameStatus.ready, **kw)
    db.add(g); db.commit(); db.refresh(g)
    return g


def _team_where_user_is(db, role: TeamRole) -> Team:
    t = Team(name=f"T-{role.value}", slug=f"t-{role.value}")
    db.add(t); db.flush()
    db.add(TeamMember(team_id=t.id, user_id=TEST_USER_ID, role=role,
                      accepted_at=datetime.now(timezone.utc)))
    db.commit(); db.refresh(t)
    return t


def test_admin_deletes_game_cascades_and_removes_r2(client, team_with_admin, db):
    g = _make_game(db, team_with_admin.id,
                   source_video_key="uploads/raw/g.mov",
                   output_video_key="outputs/g/animation.mp4")
    db.add(Clip(game_id=g.id, created_by="u", title="c", start_time=0, end_time=1))
    db.add(Comment(game_id=g.id, author_id="u", body="hi"))
    db.commit()
    gid = g.id

    with patch("Backend.api.routers.games.delete_from_r2") as mock_del:
        resp = client.delete(f"/games/{gid}")

    assert resp.status_code == 204
    mock_del.assert_any_call("uploads/raw/g.mov")
    mock_del.assert_any_call("outputs/g/animation.mp4")
    assert db.query(Game).filter(Game.id == gid).first() is None
    assert db.query(Clip).filter(Clip.game_id == gid).count() == 0
    assert db.query(Comment).filter(Comment.game_id == gid).count() == 0


def test_delete_is_best_effort_on_r2_error(client, team_with_admin, db):
    g = _make_game(db, team_with_admin.id, source_video_key="uploads/raw/g.mov")
    gid = g.id
    with patch("Backend.api.routers.games.delete_from_r2", side_effect=Exception("boom")):
        resp = client.delete(f"/games/{gid}")
    assert resp.status_code == 204
    assert db.query(Game).filter(Game.id == gid).first() is None


def test_coach_cannot_delete(client, db):
    t = _team_where_user_is(db, TeamRole.coach)
    g = _make_game(db, t.id)
    resp = client.delete(f"/games/{g.id}")
    assert resp.status_code == 403
    assert db.query(Game).filter(Game.id == g.id).first() is not None


def test_player_cannot_delete(client, db):
    t = _team_where_user_is(db, TeamRole.player)
    g = _make_game(db, t.id)
    resp = client.delete(f"/games/{g.id}")
    assert resp.status_code == 403


def test_non_member_cannot_delete(client, team_with_admin, db):
    from Backend.api.auth import get_current_user_id
    from Backend.api.main import app
    g = _make_game(db, team_with_admin.id)
    app.dependency_overrides[get_current_user_id] = lambda: "user_stranger"
    try:
        resp = client.delete(f"/games/{g.id}")
    finally:
        app.dependency_overrides[get_current_user_id] = lambda: TEST_USER_ID
    assert resp.status_code == 403
    assert db.query(Game).filter(Game.id == g.id).first() is not None


def test_admin_cannot_delete_other_teams_game(client, team_with_admin, db):
    other = Team(name="Other", slug="other-team"); db.add(other); db.flush(); db.commit()
    g = _make_game(db, other.id)
    resp = client.delete(f"/games/{g.id}")
    assert resp.status_code == 403
    assert db.query(Game).filter(Game.id == g.id).first() is not None
