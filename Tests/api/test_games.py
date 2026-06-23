from unittest.mock import patch, MagicMock


def test_upload_url_returns_url_and_key(client, team_with_admin):
    mock_s3 = MagicMock()
    mock_s3.generate_presigned_url.return_value = "https://r2.example.com/presigned"
    with patch("Backend.api.routers.games.generate_presigned_upload_url") as mock_gen:
        mock_gen.return_value = ("https://r2.example.com/presigned", "uploads/raw/abc123.mov")
        resp = client.post("/games/upload-url", json={"filename": "game.mov"})
    assert resp.status_code == 200
    body = resp.json()
    assert "url" in body
    assert "key" in body
    assert body["url"].startswith("https://")
