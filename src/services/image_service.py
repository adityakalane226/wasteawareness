"""
Image Processing & Validation Service
-------------------------------------
Handles validation of uploaded image files:
1. File size enforcement (max 5 MB)
2. MIME-type validation (JPEG, PNG, WEBP)
3. Structural verification via Pillow (detects corrupt or disguised files)
4. Local storage staging (paves the way for Amazon S3 in Phase 5)
"""

import os
import uuid
import io
from pathlib import Path
from typing import Optional, Tuple
from fastapi import UploadFile, HTTPException, status
from PIL import Image

from src.services.aws_utils import get_upload_dir

MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024  # 5 Megabytes
ALLOWED_MIME_TYPES = {"image/jpeg", "image/png", "image/webp"}
UPLOAD_DIR = get_upload_dir()


def ensure_upload_directory_exists() -> Path:
    """Ensures the writable uploads directory exists (/tmp/uploads on Lambda, uploads/ locally)."""
    upload_dir = get_upload_dir()
    upload_dir.mkdir(parents=True, exist_ok=True)
    return upload_dir


async def validate_and_save_image(file: Optional[UploadFile]) -> Tuple[Optional[str], Optional[str], Optional[bytes]]:
    """
    Validates uploaded file and stores it in Amazon S3 (or local disk).
    Returns (storage_key, access_url, raw_bytes) or (None, None, None) if no file was provided.
    """
    if file is None or not file.filename:
        return None, None, None

    # 1. Content-Type Header Verification
    if file.content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Unsupported image format '{file.content_type}'. "
                f"Allowed formats: {', '.join(ALLOWED_MIME_TYPES)}"
            )
        )

    # 2. Read bytes into memory to check size
    file_bytes = await file.read()
    if len(file_bytes) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of 5 MB (received {len(file_bytes) / (1024*1024):.2f} MB)."
        )

    # 3. Structural Integrity Verification via Pillow
    try:
        image = Image.open(io.BytesIO(file_bytes))
        image.verify()  # Validates that image stream is intact and valid format
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The uploaded file is corrupt or not a valid image."
        ) from exc

    # 4. Upload to Amazon S3 (or local staging if S3 is not yet configured)
    from src.services.s3_service import s3_service
    s3_key, image_url = s3_service.upload_image(
        file_bytes=file_bytes,
        filename=file.filename,
        content_type=file.content_type or "image/jpeg"
    )

    return s3_key, image_url, file_bytes
