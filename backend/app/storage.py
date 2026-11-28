"""Private-bucket and local filesystem storage adapters.

The database stores stable, validated object keys. S3 URLs are generated only
when serving a request and are never persisted.
"""
from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path, PurePosixPath
from typing import Protocol
from urllib.parse import quote, urlsplit

from app.core import settings


class StorageError(RuntimeError):
    """Storage is unavailable or misconfigured."""


class Storage(Protocol):
    def put(self, key: str, content: bytes, content_type: str) -> None: ...
    def url(self, key: str) -> str: ...
    def validate(self) -> None: ...


_SEGMENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def validate_key(key: str) -> str:
    """Accept only relative POSIX keys with conservative path components."""
    if not isinstance(key, str) or not key or "\\" in key or "\x00" in key:
        raise ValueError("Invalid storage key")
    path = PurePosixPath(key)
    if not path.parts or path.as_posix() != key or path.is_absolute() or any(part in {"", ".", ".."} or not _SEGMENT.fullmatch(part) for part in path.parts):
        raise ValueError("Invalid storage key")
    return path.as_posix()


class LocalStorage:
    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()

    def validate(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        safe = validate_key(key)
        result = (self.root / Path(*PurePosixPath(safe).parts)).resolve()
        if result == self.root or self.root not in result.parents:
            raise ValueError("Invalid storage key")
        return result

    def put(self, key: str, content: bytes, content_type: str) -> None:
        del content_type  # Local files are served with the validated DB MIME type.
        target = self._path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        temp_name = None
        try:
            with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as temp:
                temp_name = temp.name
                temp.write(content)
                temp.flush()
                os.fsync(temp.fileno())
            os.replace(temp_name, target)
        finally:
            if temp_name and os.path.exists(temp_name):
                os.unlink(temp_name)

    def url(self, key: str) -> str:
        target = self.path_for(key)
        if not target.is_file():
            raise FileNotFoundError("Stored file not found")
        return target.as_uri()

    def path_for(self, key: str) -> Path:
        return self._path(key)

    def read(self, key: str) -> bytes:
        return self._path(key).read_bytes()


class S3Storage:
    def __init__(self, bucket: str, region: str, expiry: int, client=None):
        if not bucket or not region:
            raise StorageError("S3 mode requires a bucket name and AWS region")
        if not 60 <= expiry <= 604800:
            raise StorageError("S3 presigned URL expiry must be between 60 and 604800 seconds")
        self.bucket = bucket
        self.region = region
        self.expiry = expiry
        if client is None:
            try:
                import boto3
                from botocore.config import Config as BotoConfig
            except ImportError as exc:
                raise StorageError("S3 mode requires boto3") from exc
            # Use the standard AWS credential provider chain (including the EC2
            # instance profile). No static keys or bucket ACLs are used.
            try:
                client = boto3.client("s3", region_name=region, config=BotoConfig(signature_version="s3v4"))
            except Exception:
                raise StorageError("Unable to initialize S3 using the configured region and AWS credential provider chain") from None
        self.client = client

    def validate(self) -> None:
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except Exception as exc:
            # Avoid logging SDK request details, which can contain account and
            # infrastructure metadata. The underlying error remains available
            # only as the chained exception to startup diagnostics.
            raise StorageError("Unable to access the configured S3 bucket with the application IAM role") from exc

    def put(self, key: str, content: bytes, content_type: str) -> None:
        safe = validate_key(key)
        try:
            self.client.put_object(Bucket=self.bucket, Key=safe, Body=content, ContentType=content_type)
        except Exception as exc:
            raise StorageError("Unable to store the uploaded file in S3") from exc

    def url(self, key: str) -> str:
        safe = validate_key(key)
        try:
            return self.client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket, "Key": safe},
                ExpiresIn=self.expiry,
            )
        except Exception as exc:
            raise StorageError("Unable to create a temporary file access link") from exc

    def read(self, key: str) -> bytes:
        safe = validate_key(key)
        try:
            return self.client.get_object(Bucket=self.bucket, Key=safe)["Body"].read()
        except Exception as exc:
            raise StorageError("Unable to read the stored file") from exc

    def exists(self, key: str) -> bool:
        safe = validate_key(key)
        try:
            self.client.head_object(Bucket=self.bucket, Key=safe)
            return True
        except Exception as exc:
            response = getattr(exc, "response", {})
            code = str(response.get("Error", {}).get("Code", ""))
            status = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if code in {"404", "NoSuchKey", "NotFound"} or status == 404:
                return False
            raise StorageError("Unable to check the S3 object") from exc


_active: Storage | None = None


def create_storage(config=settings) -> Storage:
    provider = config.storage_provider.strip().lower()
    if provider == "local":
        return LocalStorage(config.upload_dir)
    if provider == "s3":
        region = config.aws_region.strip() or config.aws_default_region.strip()
        try:
            validate_key(config.s3_public_prefix.strip("/"))
            validate_key(config.s3_private_prefix.strip("/"))
        except ValueError:
            raise StorageError("S3 prefixes must be safe relative object key prefixes") from None
        return S3Storage(config.s3_bucket_name.strip(), region, config.s3_presigned_url_expiry)
    raise StorageError("STORAGE_PROVIDER must be either local or s3")


def configure_storage(config=settings) -> Storage:
    global _active
    provider = create_storage(config)
    provider.validate()
    _active = provider
    return provider


def get_storage() -> Storage:
    global _active
    if _active is None:
        _active = create_storage(settings)
    return _active


def public_object_key(filename: str, config=settings) -> str:
    if not re.fullmatch(r"[0-9a-f]{32}\.webp", filename):
        raise ValueError("Invalid public media filename")
    prefix = config.s3_public_prefix.strip("/") or "products"
    return validate_key(f"{prefix}/{filename}")


def private_object_key(category: str, filename: str, config=settings) -> str:
    if category not in {"payment-evidence", "customer-attachments", "custom-gifts"}:
        raise ValueError("Invalid private file category")
    if not re.fullmatch(r"[0-9a-f]{32}\.webp", filename):
        raise ValueError("Invalid private media filename")
    prefix = config.s3_private_prefix.strip("/") or "private"
    return validate_key(f"{prefix}/{category}/{filename}")


def validate_private_record_key(key: str, category: str, config=settings) -> str:
    safe = validate_key(key)
    prefix = f"{config.s3_private_prefix.strip('/') or 'private'}/{category}/"
    if category not in {"payment-evidence", "customer-attachments", "custom-gifts"} or not safe.startswith(prefix):
        raise ValueError("Invalid private storage key")
    filename = safe[len(prefix):]
    if "/" in filename or not re.fullmatch(r"[0-9a-f]{32}\.webp", filename):
        raise ValueError("Invalid private storage key")
    return safe


def media_url(key: str) -> str:
    safe = validate_key(key)
    return "/media/" + quote(safe, safe="/")


def normalize_catalog_media_url(value: str | None) -> str | None:
    """Rebase legacy backend absolute media URLs to same-origin stable URLs."""
    if not value:
        return value
    path=urlsplit(value).path
    if not path.startswith("/media/"):
        return value
    key=path[len("/media/"):]
    filename=key.rsplit("/",1)[-1]
    try:
        expected=public_object_key(filename)
    except ValueError:
        return value
    return media_url(expected) if key == expected else value


def media_response(key: str, content_type: str, filename: str | None = None, redirect_s3: bool = True):
    """Serve local media, redirect public S3 media, or stream private S3 files."""
    from fastapi.responses import FileResponse, RedirectResponse, StreamingResponse

    provider = get_storage()
    if isinstance(provider, LocalStorage):
        path = provider.path_for(key)
        if not path.is_file():
            from fastapi import HTTPException
            raise HTTPException(404, "File not found")
        return FileResponse(path, media_type=content_type, filename=filename)
    if redirect_s3:
        return RedirectResponse(provider.url(key), status_code=302, headers={"Cache-Control": "no-store"})
    data=provider.read(key)
    headers={"Cache-Control":"private, no-store"}
    if filename:
        headers["Content-Disposition"]=f'inline; filename="{filename}"'
    return StreamingResponse(iter((data,)),media_type=content_type,headers=headers)
