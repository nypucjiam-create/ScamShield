"""Safe image intake: size cap, magic-byte allowlist, decompression-bomb limit, in-memory only."""

from __future__ import annotations

import io

from PIL import Image, UnidentifiedImageError

from app.core.errors import AppError

MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 25_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELS

_MAGIC = {
    b"\x89PNG\r\n\x1a\n": "png",
    b"\xff\xd8\xff": "jpeg",
    b"GIF87a": "gif",
    b"GIF89a": "gif",
    b"BM": "bmp",
}


def sniff(data: bytes) -> str | None:
    for magic, fmt in _MAGIC.items():
        if data.startswith(magic):
            return fmt
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def load_image(data: bytes) -> tuple[Image.Image, str]:
    """Validate and decode an uploaded image. Never written to disk, never executed."""
    if not data:
        raise AppError(422, "empty_file", "The uploaded file is empty")
    if len(data) > MAX_IMAGE_BYTES:
        raise AppError(
            413, "file_too_large", "Image is too large (max 5 MB)", extra={"max_bytes": MAX_IMAGE_BYTES}
        )
    fmt = sniff(data)
    if fmt is None:
        raise AppError(415, "unsupported_file_type", "Only PNG, JPEG, GIF, BMP or WEBP images are accepted")
    try:
        with Image.open(io.BytesIO(data)) as probe:
            probe.verify()
        img = Image.open(io.BytesIO(data))
        if img.width * img.height > MAX_PIXELS:
            raise AppError(413, "image_too_large", "Image resolution is too large")
        img.load()
        img = img.convert("RGB")
    except AppError:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ValueError) as exc:
        raise AppError(422, "invalid_image", "The image could not be decoded") from exc
    return img, fmt
