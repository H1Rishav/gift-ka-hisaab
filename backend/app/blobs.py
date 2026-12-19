"""Photo and voice-note files: S3 on AWS, a local folder in development.

The browser never sends big files through the API. It asks for an upload link,
PUTs the file straight to S3 (or the local dev server), then passes the key.
"""
import os
import uuid

from . import config

ALLOWED = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/webm": "webm",
    "audio/mp4": "m4a",
    "audio/mpeg": "mp3",
    "audio/ogg": "ogg",
}


def new_key(uid, kind, content_type):
    ext = ALLOWED.get(content_type)
    if not ext:
        raise ValueError(f"File type not allowed: {content_type}")
    folder = "photos" if content_type.startswith("image/") else "audio"
    if kind == "room":
        folder = "rooms"
    return f"u/{uid}/{folder}/{uuid.uuid4().hex}.{ext}"


def owns(uid, key):
    return isinstance(key, str) and key.startswith(f"u/{uid}/") and ".." not in key


class S3Blobs:
    def __init__(self, bucket, region):
        import boto3
        from botocore.config import Config

        self.bucket = bucket
        self.s3 = boto3.client(
            "s3",
            region_name=region,
            endpoint_url=f"https://s3.{region}.amazonaws.com",
            config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}),
        )

    def upload_url(self, key, content_type):
        return self.s3.generate_presigned_url(
            "put_object",
            Params={"Bucket": self.bucket, "Key": key, "ContentType": content_type},
            ExpiresIn=900,
        )

    def view_url(self, key):
        if not key:
            return None
        return self.s3.generate_presigned_url("get_object", Params={"Bucket": self.bucket, "Key": key}, ExpiresIn=3600)

    def read(self, key):
        return self.s3.get_object(Bucket=self.bucket, Key=key)["Body"].read()

    def write(self, key, data, content_type):
        self.s3.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)

    def s3_uri(self, key):
        return f"s3://{self.bucket}/{key}"


class LocalBlobs:
    def __init__(self, data_dir, base_url):
        self.root = os.path.join(data_dir, "files")
        self.base_url = base_url.rstrip("/")
        os.makedirs(self.root, exist_ok=True)

    def _path(self, key):
        path = os.path.normpath(os.path.join(self.root, key))
        if not path.startswith(os.path.normpath(self.root)):
            raise ValueError("bad key")
        return path

    def upload_url(self, key, content_type):
        return f"{self.base_url}/local-upload/{key}"

    def view_url(self, key):
        return f"{self.base_url}/local-file/{key}" if key else None

    def read(self, key):
        with open(self._path(key), "rb") as f:
            return f.read()

    def write(self, key, data, content_type=None):
        path = self._path(key)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)

    def exists(self, key):
        return os.path.exists(self._path(key))

    def s3_uri(self, key):
        return f"local://{key}"


_blobs = None


def get_blobs():
    global _blobs
    if _blobs is None:
        s = config.settings
        _blobs = S3Blobs(s.bucket, s.region) if s.store_mode == "dynamo" else LocalBlobs(s.local_data_dir, s.local_base_url)
    return _blobs


def reset():
    global _blobs
    _blobs = None
