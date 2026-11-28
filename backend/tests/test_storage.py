from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.api import read_customer_attachment
from app.core import settings
from app.main import app
from app.models import User
from app.storage import LocalStorage, S3Storage, StorageError, create_storage, private_object_key, public_object_key, validate_key, normalize_catalog_media_url


class FakeS3:
    def __init__(self):
        self.calls = []

    def head_bucket(self, **kwargs):
        self.calls.append(("head_bucket", kwargs))

    def put_object(self, **kwargs):
        self.calls.append(("put_object", kwargs))

    def generate_presigned_url(self, operation, Params, ExpiresIn):
        self.calls.append(("presign", operation, Params, ExpiresIn))
        return "https://s3.example.test/presigned"

    def get_object(self, **kwargs):
        from io import BytesIO
        self.calls.append(("get_object", kwargs))
        return {"Body": BytesIO(b"private content")}


def test_s3_put_uses_private_bucket_without_acl_and_creates_expiring_link():
    client = FakeS3()
    storage = S3Storage("gift-private", "ap-south-2", 900, client=client)
    storage.validate()
    storage.put("products/" + "a" * 32 + ".webp", b"image", "image/webp")
    url = storage.url("products/" + "a" * 32 + ".webp")
    assert url == "https://s3.example.test/presigned"
    put = next(call[1] for call in client.calls if call[0] == "put_object")
    assert put["ContentType"] == "image/webp"
    assert "ACL" not in put
    assert client.calls[-1][1:] == (
        "get_object",
        {"Bucket": "gift-private", "Key": "products/" + "a" * 32 + ".webp"},
        900,
    )


def test_s3_client_uses_default_credential_chain_without_static_keys(monkeypatch):
    import boto3
    captured = {}
    def build_client(service, **kwargs):
        captured["service"] = service
        captured.update(kwargs)
        return FakeS3()
    monkeypatch.setattr(boto3, "client", build_client)
    S3Storage("gift-private", "ap-south-2", 900)
    assert captured["service"] == "s3"
    assert captured["region_name"] == "ap-south-2"
    assert "aws_access_key_id" not in captured
    assert "aws_secret_access_key" not in captured


def test_local_storage_confines_keys_to_root(tmp_path):
    storage = LocalStorage(tmp_path)
    storage.put("private/customer-attachments/" + "b" * 32 + ".webp", b"x", "image/webp")
    assert storage.read("private/customer-attachments/" + "b" * 32 + ".webp") == b"x"
    with pytest.raises(ValueError):
        storage.put("../outside.webp", b"x", "image/webp")
    with pytest.raises(ValueError):
        validate_key("products/../../secrets")
    with pytest.raises(ValueError):
        validate_key("products//image.webp")
    with pytest.raises(ValueError):
        validate_key(".")


def test_storage_key_builders_only_allow_generated_uuid_webp_names():
    assert public_object_key("c" * 32 + ".webp") == "products/" + "c" * 32 + ".webp"
    assert private_object_key("payment-evidence", "d" * 32 + ".webp") == "private/payment-evidence/" + "d" * 32 + ".webp"
    with pytest.raises(ValueError):
        public_object_key("../anything")
    with pytest.raises(ValueError):
        private_object_key("../../", "e" * 32 + ".webp")


def test_legacy_absolute_catalog_urls_are_rebased_without_database_changes():
    filename = "f" * 32 + ".webp"
    assert normalize_catalog_media_url(f"http://localhost:8000/media/products/{filename}") == f"/media/products/{filename}"
    assert normalize_catalog_media_url("/assets/categories/birthday.webp") == "/assets/categories/birthday.webp"


def test_s3_configuration_never_falls_back_to_local():
    config = SimpleNamespace(storage_provider="s3", aws_region="", aws_default_region="", s3_bucket_name="", s3_public_prefix="products", s3_private_prefix="private", s3_presigned_url_expiry=900, upload_dir="uploads")
    with pytest.raises(StorageError, match="bucket name and AWS region"):
        create_storage(config)


def test_private_customer_attachment_is_not_found_for_another_owner():
    class DB:
        def scalar(self, _statement):
            return None

    user = User(id=uuid4(), email="customer@example.test", full_name="Customer", password_hash="unused", role="CUSTOMER", is_verified=True, is_active=True)
    with pytest.raises(HTTPException) as error:
        read_customer_attachment(uuid4(), user, DB())
    assert error.value.status_code == 404


def test_private_file_routes_require_authentication():
    with TestClient(app) as client:
        attachment = client.get(f"/api/v1/files/customer-attachments/{uuid4()}")
        evidence = client.get(f"/api/v1/admin/payment-evidence/{uuid4()}")
    assert attachment.status_code == 401
    assert evidence.status_code == 401
