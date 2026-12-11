"""Bound return photo reads and decoded pixels, then strip metadata as JPEG."""
from __future__ import annotations

import io
import warnings

import filetype
from fastapi import HTTPException, UploadFile
from PIL import Image

MAX_BYTES = 8 * 1024 * 1024
MAX_PIXELS = 20_000_000
_READ_CHUNK = 64 * 1024
_ALLOWED = {"image/jpeg", "image/png", "image/webp", "image/gif"}


async def read_upload(photo: UploadFile) -> bytes:
    """Read at most the limit plus one sentinel byte; always close the spool."""
    raw = bytearray()
    try:
        while len(raw) <= MAX_BYTES:
            chunk = await photo.read(min(_READ_CHUNK, MAX_BYTES + 1 - len(raw)))
            if not chunk:
                return bytes(raw)
            raw.extend(chunk)
        raise HTTPException(413, "image over 8 MB")
    finally:
        await photo.close()


def sniff(data: bytes) -> str:
    kind = filetype.guess(data)
    if kind is None or kind.mime not in _ALLOWED:
        raise HTTPException(415, "unsupported or unrecognised image format")
    return kind.mime


def clean_image(data: bytes) -> tuple[bytes, str]:
    if not data:
        raise HTTPException(400, "empty upload")
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "image over 8 MB")
    sniff(data)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as img:
                if img.width * img.height > MAX_PIXELS:
                    raise HTTPException(413, "image over 20 million pixels")
                img.load()
                # First frame only. A fresh image drops EXIF, ICC and other metadata.
                mode = "L" if img.mode == "L" else "RGB"
                with img.convert(mode) as converted:
                    with Image.new(mode, img.size) as clean:
                        clean.paste(converted)
                        out = io.BytesIO()
                        clean.save(out, format="JPEG", quality=88)
                        return out.getvalue(), "image/jpeg"
    except (Image.DecompressionBombWarning, Image.DecompressionBombError) as exc:
        raise HTTPException(413, "image exceeds safe pixel limit") from exc
    except (OSError, ValueError, SyntaxError) as exc:
        raise HTTPException(400, "unreadable image") from exc
