"""Upload validation, secure filename generation, and temp-file cleanup."""
from __future__ import annotations

import time
import uuid
from pathlib import Path

from PIL import Image
from werkzeug.datastructures import FileStorage

from config import Config
from utils.exceptions import (
    CorruptedImageError,
    FileTooLargeError,
    UnsupportedFormatError,
    ValidationError,
)
from utils.logger import get_logger

logger = get_logger(__name__)

# Pillow format name -> canonical extension we standardize on internally.
_PILLOW_FORMAT_EXT = {
    "JPEG": "jpg",
    "PNG": "png",
    "WEBP": "webp",
    "BMP": "bmp",
    "TIFF": "tiff",
    "GIF": "gif",
}


def allowed_extension(filename: str) -> bool:
    ext = Path(filename).suffix.lstrip(".").lower()
    return ext in Config.ALLOWED_EXTENSIONS


def validate_file_size(file: FileStorage) -> int:
    """Return size in bytes; raises if the file is empty or over the limit."""
    file.stream.seek(0, 2)
    size = file.stream.tell()
    file.stream.seek(0)

    if size == 0:
        raise ValidationError("The uploaded file is empty.", code="empty_file")
    if size > Config.MAX_CONTENT_LENGTH:
        raise FileTooLargeError(
            f"File exceeds the {Config.MAX_CONTENT_LENGTH_MB}MB limit."
        )
    return size


def validate_image(file: FileStorage) -> str:
    """
    Validate the file is a genuine, readable image (not just correctly named).
    Returns the real Pillow-detected format's canonical extension.
    Guards against disguised executables / polyglot files by content-sniffing.
    """
    if not file.filename or not allowed_extension(file.filename):
        raise UnsupportedFormatError(
            "Unsupported file extension. Allowed: "
            + ", ".join(sorted(Config.ALLOWED_EXTENSIONS))
        )

    file.stream.seek(0)
    try:
        with Image.open(file.stream) as img:
            img.verify()
    except Exception as exc:
        logger.warning("Rejected corrupted/invalid image %s: %s", file.filename, exc)
        raise CorruptedImageError() from exc
    finally:
        file.stream.seek(0)

    # Re-open after verify() (verify() leaves the file object unusable for further reads)
    with Image.open(file.stream) as img:
        detected_format = (img.format or "").upper()

    file.stream.seek(0)

    real_ext = _PILLOW_FORMAT_EXT.get(detected_format)
    if not real_ext:
        raise UnsupportedFormatError(
            f"Detected image format '{detected_format}' is not supported."
        )
    return real_ext


def generate_secure_filename(extension: str) -> str:
    """UUID4-based filename — never trust the client-supplied name, prevents overwrite."""
    return f"{uuid.uuid4().hex}.{extension.lstrip('.').lower()}"


def cleanup_old_files(*folders: Path, ttl_minutes: int | None = None) -> int:
    """Delete files older than the TTL from the given folders. Returns count removed."""
    ttl = ttl_minutes if ttl_minutes is not None else Config.FILE_TTL_MINUTES
    cutoff = time.time() - (ttl * 60)
    removed = 0

    for folder in folders:
        if not folder.exists():
            continue
        for path in folder.iterdir():
            if path.name == ".gitkeep" or not path.is_file():
                continue
            try:
                if path.stat().st_mtime < cutoff:
                    path.unlink()
                    removed += 1
            except OSError as exc:
                logger.warning("Failed to remove stale file %s: %s", path, exc)

    if removed:
        logger.info("Cleanup removed %d stale file(s)", removed)
    return removed


def validate_batch_size(file_count: int) -> None:
    if file_count == 0:
        raise ValidationError("No files were uploaded.", code="empty_batch")
    if file_count > Config.MAX_FILES_PER_BATCH:
        raise ValidationError(
            f"Too many files. Maximum {Config.MAX_FILES_PER_BATCH} per batch.",
            code="batch_too_large",
        )
