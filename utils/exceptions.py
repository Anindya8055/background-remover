"""Typed application errors that map cleanly to JSON error responses."""
from __future__ import annotations


class AppError(Exception):
    """Base class for all expected/handled application errors."""

    status_code = 400

    def __init__(self, message: str, status_code: int | None = None, code: str = "error"):
        super().__init__(message)
        self.message = message
        self.code = code
        if status_code is not None:
            self.status_code = status_code

    def to_dict(self) -> dict:
        return {"error": self.message, "code": self.code}


class ValidationError(AppError):
    status_code = 400

    def __init__(self, message: str, code: str = "validation_error"):
        super().__init__(message, code=code)


class FileTooLargeError(AppError):
    status_code = 413

    def __init__(self, message: str = "File exceeds the maximum allowed size."):
        super().__init__(message, code="file_too_large")


class UnsupportedFormatError(ValidationError):
    def __init__(self, message: str = "Unsupported or unrecognized image format."):
        super().__init__(message, code="unsupported_format")


class CorruptedImageError(ValidationError):
    def __init__(self, message: str = "The uploaded file is not a valid, readable image."):
        super().__init__(message, code="corrupted_image")


class JobNotFoundError(AppError):
    status_code = 404

    def __init__(self, message: str = "Job not found or has expired."):
        super().__init__(message, code="job_not_found")


class ProcessingError(AppError):
    status_code = 500

    def __init__(self, message: str = "Background removal failed."):
        super().__init__(message, code="processing_error")
