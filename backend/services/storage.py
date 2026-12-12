"""Audio storage behind an interface (spec section 4).

- S3Storage: the private bucket; playback through presigned URLs.
- LocalFakeStorage: files under <repo>/.local_audio/, served by a DEBUG-only view,
  so local development needs no AWS account (spec section 9).
- MemoryStorage: for tests.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol
from urllib.parse import quote

from django.conf import settings


class AudioStorage(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> None: ...
    def exists(self, key: str) -> bool: ...
    def url(self, key: str, expires: int | None = None) -> str: ...


def _expires(expires: int | None) -> int:
    return expires if expires is not None else settings.AUDIO_URL_EXPIRES


class S3Storage:
    def __init__(self, bucket: str, region: str, client=None):
        if client is None:
            import boto3
            from botocore.config import Config

            client = boto3.client("s3", region_name=region, config=Config(signature_version="s3v4"))
        self.bucket = bucket
        self.client = client

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)

    def exists(self, key: str) -> bool:
        from botocore.exceptions import ClientError

        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") in {"404", "NoSuchKey", "NotFound"}:
                return False
            raise

    def url(self, key: str, expires: int | None = None) -> str:
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": key},
            ExpiresIn=_expires(expires),
        )


class LocalFakeStorage:
    def __init__(self, root: Path):
        self.root = Path(root)

    def path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if self.root.resolve() not in path.parents:
            raise ValueError(f"key escapes storage root: {key!r}")
        return path

    def put(self, key: str, data: bytes, content_type: str) -> None:
        path = self.path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def exists(self, key: str) -> bool:
        return self.path(key).is_file()

    def url(self, key: str, expires: int | None = None) -> str:
        return f"/dev-audio/{quote(key)}"


class MemoryStorage:
    def __init__(self):
        self.objects: dict[str, tuple[bytes, str]] = {}

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self.objects[key] = (data, content_type)

    def exists(self, key: str) -> bool:
        return key in self.objects

    def url(self, key: str, expires: int | None = None) -> str:
        return f"https://memory.invalid/{quote(key)}?expires={_expires(expires)}"


def get_storage() -> AudioStorage:
    backend = settings.AUDIO_STORAGE
    if backend == "s3":
        if not settings.S3_BUCKET or not settings.AWS_REGION:
            raise RuntimeError("AUDIO_STORAGE=s3 needs S3_BUCKET and AWS_REGION")
        return S3Storage(settings.S3_BUCKET, settings.AWS_REGION)
    if backend == "fake":
        return LocalFakeStorage(settings.LOCAL_AUDIO_ROOT)
    raise RuntimeError(f"unknown AUDIO_STORAGE {backend!r} (use 's3' or 'fake')")
