def test_create_game_level_comment(client, team_with_admin, game):
    resp = client.post(f"/games/{game.id}/comments", json={"body": "Watch the defense here"})
    assert resp.status_code == 201
    body = resp.json()
    assert body["body"] == "Watch the defense here"
    assert body["clip_id"] is None
    assert body["timestamp_ref"] is None


def test_create_comment_with_timestamp(client, team_with_admin, game):
    resp = client.post(f"/games/{game.id}/comments", json={
        "body": "Look at player 5",
        "timestamp_ref": 34.5,
    })
    assert resp.status_code == 201
    assert resp.json()["timestamp_ref"] == 34.5


def test_list_comments_for_game(client, team_with_admin, game):
    client.post(f"/games/{game.id}/comments", json={"body": "Comment 1"})
    client.post(f"/games/{game.id}/comments", json={"body": "Comment 2"})
    resp = client.get(f"/games/{game.id}/comments")
    assert resp.status_code == 200
    assert len(resp.json()) == 2


def test_delete_comment_by_author(client, team_with_admin, game):
    create = client.post(f"/games/{game.id}/comments", json={"body": "Delete me"})
    comment_id = create.json()["id"]
    resp = client.delete(f"/comments/{comment_id}")
    assert resp.status_code == 204


def test_toggle_reaction_adds_then_removes(client, team_with_admin, game):
    create = client.post(f"/games/{game.id}/comments", json={"body": "Nice play"})
    comment_id = create.json()["id"]
    # Add reaction
    resp = client.post(f"/comments/{comment_id}/reactions", json={"emoji": "🔥"})
    assert resp.status_code == 200
    assert any(r["emoji"] == "🔥" for r in resp.json()["reactions"])
    # Toggle off — same user same emoji removes it
    resp2 = client.post(f"/comments/{comment_id}/reactions", json={"emoji": "🔥"})
    assert resp2.status_code == 200
    assert not any(r["emoji"] == "🔥" for r in resp2.json()["reactions"])
