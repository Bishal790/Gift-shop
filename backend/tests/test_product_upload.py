from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image

from app import api
from app.core import settings
from app.db import get_db
from app.main import app
from app.models import FileUpload, User


class UploadDB:
    def __init__(self):
        self.added = []
        self.commits = 0

    def add(self, value):
        self.added.append(value)

    def commit(self):
        self.commits += 1


def png_bytes():
    output = BytesIO()
    Image.new("RGB", (4, 4), color=(132, 76, 180)).save(output, format="PNG")
    return output.getvalue()


def test_product_image_upload_accepts_multipart_and_writes_webp_to_isolated_storage(monkeypatch):
    user = User(id=uuid4(), email="admin@example.com", full_name="Admin", password_hash="unused", role="SUPER_ADMIN", is_verified=True, is_active=True)
    db = UploadDB()
    with TemporaryDirectory(prefix="giftstudio-upload-test-", dir=Path(__file__).parent) as root:
        root_path=Path(root)
        monkeypatch.setattr(settings, "upload_dir", str(root_path))
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[api.admin] = lambda: user
        try:
            with TestClient(app) as client:
                response = client.post("/api/v1/admin/files/product-image", files={"file": ("gift.png", png_bytes(), "image/png")})
            assert response.status_code == 201
            uploaded = response.json()
            path = root_path / "products" / uploaded["image_url"].rsplit("/", 1)[-1]
            assert path.is_file()
            with Image.open(path) as image:
                assert image.format == "WEBP"
            metadata = next(item for item in db.added if isinstance(item, FileUpload))
            assert metadata.is_private is False
            assert metadata.owner_id == user.id
            assert db.commits == 1
        finally:
            app.dependency_overrides.clear()


def test_product_image_upload_rejects_invalid_content_without_saving(monkeypatch):
    user = User(id=uuid4(), email="admin@example.com", full_name="Admin", password_hash="unused", role="SUPER_ADMIN", is_verified=True, is_active=True)
    db = UploadDB()
    with TemporaryDirectory(prefix="giftstudio-upload-test-", dir=Path(__file__).parent) as root:
        monkeypatch.setattr(settings, "upload_dir", root)
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[api.admin] = lambda: user
        try:
            with TestClient(app) as client:
                response = client.post("/api/v1/admin/files/product-image", files={"file": ("not-an-image.png", b"not an image", "image/png")})
            assert response.status_code == 415
            assert db.added == []
            assert db.commits == 0
        finally:
            app.dependency_overrides.clear()
