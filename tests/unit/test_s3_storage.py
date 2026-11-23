
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.integrations.storage.s3 import S3Storage


def make_settings(
    *,
    bucket_name: str | None = "cognexa-test-bucket",
    region: str = "ap-south-1",
    access_key: str | None = None,
    secret_key: str | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        s3_bucket_name=bucket_name,
        aws_region=region,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
    )


def test_s3_storage_initializes_with_injected_client() -> None:
    mock_client = MagicMock()

    with patch(
        "app.integrations.storage.s3.get_settings",
        return_value=make_settings(),
    ):
        storage = S3Storage(client=mock_client)

    assert storage.bucket_name == "cognexa-test-bucket"
    assert storage.client is mock_client


def test_s3_storage_rejects_missing_bucket_name() -> None:
    with patch(
        "app.integrations.storage.s3.get_settings",
        return_value=make_settings(bucket_name=None),
    ):
        with pytest.raises(ValueError, match="S3_BUCKET_NAME"):
            S3Storage(client=MagicMock())


def test_s3_storage_rejects_incomplete_aws_credentials() -> None:
    settings = make_settings(access_key="test-access-key")

    with patch(
        "app.integrations.storage.s3.get_settings",
        return_value=settings,
    ):
        with pytest.raises(ValueError, match="must be configured together"):
            S3Storage()


def test_s3_storage_creates_boto3_client() -> None:
    mock_client = MagicMock()

    with (
        patch(
            "app.integrations.storage.s3.get_settings",
            return_value=make_settings(
                access_key="test-access-key",
                secret_key="test-secret-key",
            ),
        ),
        patch(
            "app.integrations.storage.s3.boto3.client",
            return_value=mock_client,
        ) as boto_client,
    ):
        storage = S3Storage()

    boto_client.assert_called_once_with(
        "s3",
        region_name="ap-south-1",
        aws_access_key_id="test-access-key",
        aws_secret_access_key="test-secret-key",
    )
    assert storage.client is mock_client


def test_delete_object_calls_s3_with_correct_bucket_and_key() -> None:
    mock_client = MagicMock()

    with patch(
        "app.integrations.storage.s3.get_settings",
        return_value=make_settings(),
    ):
        storage = S3Storage(client=mock_client)

    storage.delete_object("documents/policy.pdf")

    mock_client.delete_object.assert_called_once_with(
        Bucket="cognexa-test-bucket",
        Key="documents/policy.pdf",
    )


@pytest.mark.parametrize("storage_key", ["", " ", "   "])
def test_delete_object_rejects_empty_storage_key(storage_key: str) -> None:
    mock_client = MagicMock()

    with patch(
        "app.integrations.storage.s3.get_settings",
        return_value=make_settings(),
    ):
        storage = S3Storage(client=mock_client)

    with pytest.raises(ValueError, match="Storage key cannot be empty"):
        storage.delete_object(storage_key)

    mock_client.delete_object.assert_not_called()


def test_delete_object_propagates_s3_errors() -> None:
    mock_client = MagicMock()
    mock_client.delete_object.side_effect = RuntimeError("S3 unavailable")

    with patch(
        "app.integrations.storage.s3.get_settings",
        return_value=make_settings(),
    ):
        storage = S3Storage(client=mock_client)

    with pytest.raises(RuntimeError, match="S3 unavailable"):
        storage.delete_object("documents/policy.pdf")
