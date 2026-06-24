import os
from unittest.mock import patch, MagicMock


def test_download_from_r2_calls_get_object(tmp_path):
    dest = str(tmp_path / "video.mov")
    mock_s3 = MagicMock()
    mock_s3.get_object.return_value = {
        "Body": MagicMock(read=lambda: b"fake video bytes")
    }
    with patch("Backend.worker.r2_transfer._client", return_value=mock_s3):
        from Backend.worker.r2_transfer import download_from_r2
        download_from_r2("uploads/raw/abc.mov", dest)
    mock_s3.get_object.assert_called_once_with(
        Bucket=os.environ["R2_BUCKET_NAME"], Key="uploads/raw/abc.mov"
    )


def test_upload_to_r2_calls_upload_file(tmp_path):
    src = tmp_path / "output.mp4"
    src.write_bytes(b"fake mp4")
    mock_s3 = MagicMock()
    with patch("Backend.worker.r2_transfer._client", return_value=mock_s3):
        from Backend.worker.r2_transfer import upload_to_r2
        upload_to_r2(str(src), "outputs/game1/animation.mp4")
    mock_s3.upload_file.assert_called_once_with(
        str(src), os.environ["R2_BUCKET_NAME"], "outputs/game1/animation.mp4"
    )
