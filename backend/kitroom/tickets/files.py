"""What may be attached. The type is read from the bytes, never from the name or the header."""

from __future__ import annotations

import warnings
from io import BytesIO
from pathlib import PurePosixPath, PureWindowsPath
from typing import Any

from django.conf import settings
from django.core.files.uploadedfile import UploadedFile
from PIL import Image, UnidentifiedImageError
from rest_framework.exceptions import ErrorDetail, ValidationError

IMAGES = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}
EXTENSIONS = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
    "text/plain": ".txt",
}


def _refuse(code: str, text: str) -> ValidationError:
    return ValidationError({"file": [ErrorDetail(text, code=code)]})


def _image_type(raw: bytes) -> str | None:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw), formats=list(IMAGES)) as image:
                width, height = image.size
                if width * height > settings.ATTACHMENT_MAX_PIXELS:
                    raise _refuse("too_many_pixels", "The picture is too large.")
                kind = IMAGES[image.format or ""]
                image.verify()
                return kind
    except UnidentifiedImageError:
        return None
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as error:
        raise _refuse("too_many_pixels", "The picture is too large.") from error
    except (OSError, SyntaxError, ValueError, KeyError) as error:
        raise _refuse("broken_file", "The picture is damaged.") from error


def _is_text(raw: bytes) -> bool:
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return all(char.isprintable() or char in "\r\n\t\ufeff" for char in text)


def sniff(raw: bytes) -> str:
    kind = _image_type(raw)
    if kind:
        return kind
    if raw.startswith(b"%PDF-") and b"%%EOF" in raw[-2048:]:
        return "application/pdf"
    if _is_text(raw):
        return "text/plain"
    raise _refuse("type_not_allowed", "Only PNG, JPEG, WebP, PDF and plain text are accepted.")


def clean_name(name: str, content_type: str) -> str:
    """Keeps the readable part of the name and sets the ending that fits the real type."""
    base = PureWindowsPath(PurePosixPath(name).name).name
    stem = PurePosixPath(base).stem
    stem = "".join(char for char in stem if char.isprintable() and char not in '<>:"/\\|?*')
    return f"{stem.strip(' .')[:120] or 'file'}{EXTENSIONS[content_type]}"


def check_upload(upload: UploadedFile[Any]) -> tuple[bytes, str, str]:
    """Returns the content, the real type and a safe name, or refuses the file."""
    limit = settings.ATTACHMENT_MAX_BYTES
    if (upload.size or 0) > limit:
        raise _refuse("file_too_big", "The file is too big.")
    raw = upload.read(limit + 1)
    if len(raw) > limit:
        raise _refuse("file_too_big", "The file is too big.")
    if not raw:
        raise _refuse("empty", "The file is empty.")
    content_type = sniff(raw)
    return raw, content_type, clean_name(upload.name or "", content_type)
