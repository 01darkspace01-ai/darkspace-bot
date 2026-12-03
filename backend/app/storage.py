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


DB_PREFIX = "db:"


def heic_to_jpeg(data: bytes) -> bytes | None:
    """iPhone photos (HEIC) do not display in most browsers: store them as JPEG."""
    try:
        import io

        from PIL import Image, ImageOps
        from pillow_heif import register_heif_opener

        register_heif_opener()
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
        out = io.BytesIO()
        img.convert("RGB").save(out, "JPEG", quality=88, optimize=True)
        return out.getvalue()
    except Exception:  # noqa: BLE001 - keep the original file if conversion fails
        return None


def prepare_upload(data: bytes, filename: str, declared_mime: str | None) -> tuple[bytes, str, str]:
    """Validate an upload and normalise it. Returns (data, filename, mime)."""
    settings = get_settings()
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise FileRejected("err.file_too_large")
    mime = detect_mime(filename, declared_mime, data[:16])
    if mime not in ALLOWED_MIME:
        raise FileRejected("err.file_type")
    if mime in ("image/heic", "image/heif"):
        jpeg = heic_to_jpeg(data)
        if jpeg:
            stem = filename.rsplit(".", 1)[0] if "." in filename else filename
            return jpeg, f"{stem or 'photo'}.jpg", "image/jpeg"
    return data, filename, mime


def save_bytes(data: bytes, filename: str, declared_mime: str | None = None) -> tuple[str, str]:
    """Validate and store bytes, return (path, mime). Raises FileRejected.

    With FILE_STORAGE=db the path is a "db:" marker and the caller stores the bytes in FileBlob."""
    settings = get_settings()
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise FileRejected("err.file_too_large")
    mime = detect_mime(filename, declared_mime, data[:16])
    if mime not in ALLOWED_MIME:
        raise FileRejected("err.file_type")
    ext = mimetypes.guess_extension(mime) or ""
    if mime == "image/jpeg":
        ext = ".jpg"
    if settings.file_storage == "db":
        return f"{DB_PREFIX}{secrets.token_hex(8)}{ext}", mime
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


async def read_bytes(session, f) -> bytes:
    """Return the content of a StoredFile from the database or the disk."""
    if f.path.startswith(DB_PREFIX):
        from sqlalchemy import select

        from .models import FileBlob

        data = await session.scalar(select(FileBlob.data).where(FileBlob.file_id == f.id))
        if data is None:
            raise FileNotFoundError(f.path)
        return bytes(data)
    return full_path(f.path).read_bytes()
