"""AI background removal (rembg / U^2-Net) and post-processing."""
from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageFilter
from rembg import new_session, remove

from config import Config
from utils.exceptions import ProcessingError
from utils.logger import get_logger

logger = get_logger(__name__)

_SESSION = None


def get_session():
    """Lazily create one global rembg session (model load is the expensive part)."""
    global _SESSION
    if _SESSION is None:
        logger.info("Loading rembg model '%s' ...", Config.REMBG_MODEL)
        _SESSION = new_session(Config.REMBG_MODEL)
        logger.info("Model loaded.")
    return _SESSION


def _load_as_rgb_frame(path: Path) -> Image.Image:
    """Open any supported format and return a single RGB frame (first frame for GIF)."""
    with Image.open(path) as img:
        if getattr(img, "is_animated", False):
            img.seek(0)
        if img.mode not in ("RGB", "RGBA"):
            img = img.convert("RGBA") if "A" in img.mode else img.convert("RGB")
        return img.copy()


def remove_background(source_path: Path) -> Image.Image:
    """Run AI background removal. Returns an RGBA PIL Image with a transparent background."""
    try:
        frame = _load_as_rgb_frame(source_path)
        buf = io.BytesIO()
        frame.save(buf, format="PNG")
        input_bytes = buf.getvalue()

        output_bytes = remove(input_bytes, session=get_session())
        result = Image.open(io.BytesIO(output_bytes)).convert("RGBA")
        return result
    except ProcessingError:
        raise
    except Exception as exc:
        logger.error("Background removal failed for %s: %s", source_path, exc)
        raise ProcessingError(f"Background removal failed: {exc}") from exc


def apply_white_background(rgba: Image.Image) -> Image.Image:
    return apply_color_background(rgba, "#FFFFFF")


def apply_color_background(rgba: Image.Image, hex_color: str) -> Image.Image:
    hex_color = hex_color.lstrip("#")
    if len(hex_color) != 6:
        hex_color = "FFFFFF"
    try:
        rgb = tuple(int(hex_color[i : i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        rgb = (255, 255, 255)

    background = Image.new("RGBA", rgba.size, rgb + (255,))
    background.alpha_composite(rgba)
    return background.convert("RGB")


def apply_blur_background(original_path: Path, rgba_subject: Image.Image, radius: int = 18) -> Image.Image:
    """Composite the cutout subject over a blurred version of the original photo."""
    original = _load_as_rgb_frame(original_path).convert("RGB").resize(rgba_subject.size)
    blurred = original.filter(ImageFilter.GaussianBlur(radius)).convert("RGBA")
    blurred.alpha_composite(rgba_subject)
    return blurred.convert("RGB")


def compress_png(image: Image.Image, path: Path) -> None:
    """Save with PNG optimization to keep output file size reasonable."""
    image.save(path, format="PNG", optimize=True)
