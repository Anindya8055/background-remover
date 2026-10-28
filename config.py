"""Central configuration, sourced from environment variables."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent


def _bool(name: str, default: str = "False") -> bool:
    return os.getenv(name, default).strip().lower() in ("1", "true", "yes", "on")


def _list(name: str, default: str = "") -> list[str]:
    raw = os.getenv(name, default)
    return [item.strip().lower() for item in raw.split(",") if item.strip()]


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key-change-me")
    DEBUG = _bool("FLASK_DEBUG", "False")

    MAX_CONTENT_LENGTH_MB = int(os.getenv("MAX_CONTENT_LENGTH_MB", "15"))
    MAX_CONTENT_LENGTH = MAX_CONTENT_LENGTH_MB * 1024 * 1024
    MAX_FILES_PER_BATCH = int(os.getenv("MAX_FILES_PER_BATCH", "15"))
    ALLOWED_EXTENSIONS = set(
        _list("ALLOWED_EXTENSIONS", "png,jpg,jpeg,webp,bmp,tiff,tif,gif")
    )

    UPLOAD_FOLDER = BASE_DIR / os.getenv("UPLOAD_FOLDER", "uploads")
    PROCESSED_FOLDER = BASE_DIR / os.getenv("PROCESSED_FOLDER", "processed")
    LOG_FOLDER = BASE_DIR / os.getenv("LOG_FOLDER", "logs")

    FILE_TTL_MINUTES = int(os.getenv("FILE_TTL_MINUTES", "30"))
    CLEANUP_INTERVAL_MINUTES = int(os.getenv("CLEANUP_INTERVAL_MINUTES", "10"))

    REMBG_MODEL = os.getenv("REMBG_MODEL", "u2net")

    CORS_ALLOWED_ORIGINS = _list("CORS_ALLOWED_ORIGINS", "")
    TRUST_PROXY = _bool("TRUST_PROXY", "False")

    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

    @classmethod
    def ensure_storage_dirs(cls) -> None:
        for folder in (cls.UPLOAD_FOLDER, cls.PROCESSED_FOLDER, cls.LOG_FOLDER):
            folder.mkdir(parents=True, exist_ok=True)


def get_config() -> type[Config]:
    return Config
