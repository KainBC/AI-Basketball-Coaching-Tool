import os
from unittest.mock import patch, MagicMock

os.environ.setdefault("R2_BUCKET_NAME", "test-bucket")
os.environ.setdefault("R2_ENDPOINT_URL", "https://placeholder.r2.dev")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "x")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "x")


def test_delete_from_r2_calls_delete_object():
    mock_s3 = MagicMock()
    with patch("Backend.api.r2._client", return_value=mock_s3):
        from Backend.api.r2 import delete_from_r2
        delete_from_r2("uploads/raw/abc.mov")
    mock_s3.delete_object.assert_called_once_with(
        Bucket=os.environ["R2_BUCKET_NAME"], Key="uploads/raw/abc.mov"
    )


def test_generate_presigned_get_url_calls_get_object():
    from unittest.mock import patch, MagicMock
    mock_s3 = MagicMock()
    mock_s3.generate_presigned_url.return_value = "https://signed"
    with patch("Backend.api.r2._client", return_value=mock_s3):
        from Backend.api.r2 import generate_presigned_get_url
        url = generate_presigned_get_url("thumbnails/g.jpg")
    assert url == "https://signed"
    args, kwargs = mock_s3.generate_presigned_url.call_args
    assert args[0] == "get_object"
    assert kwargs["Params"]["Key"] == "thumbnails/g.jpg"
