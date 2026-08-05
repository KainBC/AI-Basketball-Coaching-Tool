from unittest.mock import patch
from Backend.api.models import Game, GameStatus


def _game(db, team_id, **kw):
    g = Game(team_id=team_id, title="G", status=GameStatus.ready, **kw)
    db.add(g); db.commit(); db.refresh(g)
    return g


def test_list_and_get_include_presigned_thumbnail_url(client, team_with_admin, db):
    g1 = _game(db, team_with_admin.id, thumbnail_key="thumbnails/g1.jpg")
    g2 = _game(db, team_with_admin.id)  # no thumbnail

    with patch("Backend.api.routers.games.generate_presigned_get_url", return_value="https://signed/thumb") as mock:
        list_resp = client.get("/games")
        get_resp = client.get(f"/games/{g1.id}")

    by_id = {g["id"]: g for g in list_resp.json()}
    assert by_id[g1.id]["thumbnail_url"] == "https://signed/thumb"
    assert by_id[g2.id]["thumbnail_url"] is None
    assert get_resp.json()["thumbnail_url"] == "https://signed/thumb"
    mock.assert_any_call("thumbnails/g1.jpg")
