"""Private file storage on local disk (mount a persistent disk at UPLOAD_DIR)."""

import mimetypes
import secrets
from datetime import datetime, timezone
from pathlib import Path

from .config import get_settings

ALLOWED_MIME = {"image/jpeg", "image/png", "image/webp", "image/heic", "image/heif", "application/pdf"}


class FileRejected(Exception):
    def __init__(self, code: str):
        self.code = code


def detect_mime(filename: str, declared: str | None, head: bytes) -> str:
    if head.startswith(b"%PDF"):
        return "application/pdf"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"\x89PNG"):
        return "image/png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    if head[4:12] in (b"ftypheic", b"ftypheix", b"ftypmif1", b"ftypmsf1"):
        return "image/heic"
    return declared or mimetypes.guess_type(filename)[0] or "application/octet-stream"


def save_bytes(data: bytes, filename: str, declared_mime: str | None = None) -> tuple[str, str]:
    """Store bytes, return (relative_path, mime). Raises FileRejected."""
    settings = get_settings()
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise FileRejected("err.file_too_large")
    mime = detect_mime(filename, declared_mime, data[:16])
    if mime not in ALLOWED_MIME:
        raise FileRejected("err.file_type")
    ext = mimetypes.guess_extension(mime) or ""
    if mime == "image/jpeg":
        ext = ".jpg"
    sub = datetime.now(timezone.utc).strftime("%Y/%m")
    rel = f"{sub}/{secrets.token_hex(16)}{ext}"
    full = settings.upload_dir / rel
    full.parent.mkdir(parents=True, exist_ok=True)
    full.write_bytes(data)
    return rel, mime


def full_path(rel: str) -> Path:
    base = get_settings().upload_dir.resolve()
    p = (base / rel).resolve()
    if base not in p.parents:
        raise FileNotFoundError(rel)
    return p
