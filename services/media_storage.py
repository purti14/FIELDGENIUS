"""Persistent media storage abstraction for FIELDGENIUS (Local Disk + Cloudflare R2 / S3).

- Local mode (`STORAGE_BACKEND=local`): reads/writes under `instance/uploads/` identically
  to the local offline-first MVP.
- Cloud mode (`STORAGE_BACKEND=r2` or `s3`): stores photographs, OpenCV overlays,
  comparison diffs, and audio clips in Cloudflare R2 (or S3-compatible Supabase Storage)
  and serves authorized downloads via short-lived presigned URLs.
"""

from __future__ import annotations

import mimetypes
import uuid
from pathlib import Path
from typing import Any

from flask import redirect, send_from_directory

from config import Config

_s3_client: Any = None


def _get_s3_client():
    """Lazily initialize a boto3 S3 client configured for Cloudflare R2 or S3 storage."""
    global _s3_client
    if _s3_client is not None:
        return _s3_client

    import boto3
    from botocore.config import Config as BotoConfig

    endpoint = Config.resolved_s3_endpoint()
    if not endpoint:
        raise RuntimeError(
            "STORAGE_BACKEND is set to R2/S3, but neither R2_ENDPOINT_URL nor R2_ACCOUNT_ID is configured."
        )

    _s3_client = boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=Config.R2_ACCESS_KEY_ID,
        aws_secret_access_key=Config.R2_SECRET_ACCESS_KEY,
        region_name=Config.R2_REGION or "auto",
        config=BotoConfig(signature_version="s3v4"),
    )
    return _s3_client


def normalize_key(key_or_url: str | None) -> str:
    """Normalize a stored relative path or /uploads/... URL into a clean storage key."""
    if not key_or_url:
        return ""
    clean = str(key_or_url).strip().replace("\\", "/")
    if clean.startswith("/uploads/"):
        clean = clean[len("/uploads/") :]
    clean = clean.lstrip("/")
    if ".." in clean.split("/"):
        raise ValueError("Invalid media path.")
    return clean


def build_object_key(
    prefix: str,
    ext: str,
    workspace_id: int | None = None,
    stem_override: str | None = None,
) -> str:
    """Create a collision-safe storage key, namespaced by workspace when multi-user."""
    safe_ext = ext.lstrip(".").lower()
    filename = f"{stem_override}.{safe_ext}" if stem_override else f"{prefix}_{uuid.uuid4().hex[:10]}.{safe_ext}"
    if workspace_id is not None:
        return f"ws_{workspace_id}/{filename}"
    return filename


def _guess_content_type(key: str, fallback: str = "application/octet-stream") -> str:
    guessed, _ = mimetypes.guess_type(key)
    if guessed:
        return guessed
    if key.lower().endswith(".webm"):
        return "audio/webm"
    if key.lower().endswith(".jpg") or key.lower().endswith(".jpeg"):
        return "image/jpeg"
    return fallback


def save_bytes(key: str, data: bytes, content_type: str | None = None) -> str:
    """Persist raw bytes to local instance/uploads/ or Cloudflare R2/S3."""
    clean_key = normalize_key(key)
    if not clean_key:
        raise ValueError("Media storage key cannot be empty.")
    if not data:
        raise ValueError("Uploaded file is empty.")

    if Config.is_r2_storage():
        client = _get_s3_client()
        client.put_object(
            Bucket=Config.R2_BUCKET_NAME,
            Key=clean_key,
            Body=data,
            ContentType=content_type or _guess_content_type(clean_key),
        )
        return clean_key

    Config.ensure_directories()
    dest = Config.UPLOAD_DIR / clean_key
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return clean_key


def save_file(key: str, local_path: Path, content_type: str | None = None) -> str:
    """Persist a local file (e.g., generated OpenCV JPEG) to local disk or R2/S3."""
    return save_bytes(key, Path(local_path).read_bytes(), content_type=content_type)


def read_bytes(key_or_url: str | None) -> bytes | None:
    """Read raw media bytes from R2/S3 or local disk; return None if missing."""
    clean_key = normalize_key(key_or_url)
    if not clean_key:
        return None

    if Config.is_r2_storage():
        try:
            client = _get_s3_client()
            resp = client.get_object(Bucket=Config.R2_BUCKET_NAME, Key=clean_key)
            return resp["Body"].read()
        except Exception:
            # Fallback to local disk if file exists locally during hybrid migration
            local_fallback = Config.UPLOAD_DIR / clean_key
            return local_fallback.read_bytes() if local_fallback.exists() else None

    local_path = Config.UPLOAD_DIR / clean_key
    if not local_path.exists():
        return None
    return local_path.read_bytes()


def download_to_temp(key_or_url: str | None, temp_dir: Path) -> Path | None:
    """Materialize a stored object into `temp_dir` for OpenCV or ReportLab processing."""
    clean_key = normalize_key(key_or_url)
    if not clean_key:
        return None

    if not Config.is_r2_storage():
        local_path = Config.UPLOAD_DIR / clean_key
        return local_path if local_path.exists() else None

    data = read_bytes(clean_key)
    if not data:
        return None
    out_path = temp_dir / Path(clean_key).name
    out_path.write_bytes(data)
    return out_path


def serve_media_response(key: str):
    """Serve an authorized media object from local disk or via short-lived R2 presigned URL."""
    clean_key = normalize_key(key)
    if Config.is_r2_storage():
        client = _get_s3_client()
        presigned = client.generate_presigned_url(
            "get_object",
            Params={"Bucket": Config.R2_BUCKET_NAME, "Key": clean_key},
            ExpiresIn=Config.R2_PRESIGN_EXPIRY_SEC,
        )
        return redirect(presigned, code=302)

    Config.ensure_directories()
    return send_from_directory(str(Config.UPLOAD_DIR), clean_key)


def health_summary() -> dict[str, Any]:
    """Return non-sensitive storage backend status for /api/health."""
    if Config.is_r2_storage():
        return {
            "backend": Config.STORAGE_BACKEND,
            "persistent_cloud_storage": True,
            "bucket": Config.R2_BUCKET_NAME,
            "presigned_urls": True,
        }
    return {
        "backend": "local",
        "persistent_cloud_storage": False,
        "upload_dir": "instance/uploads",
    }
