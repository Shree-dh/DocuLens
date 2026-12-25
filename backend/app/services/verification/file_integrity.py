
import io
from pathlib import Path
from typing import Any

import fitz
from PIL import Image

from app.core.config import MAX_UPLOAD_MB, MAX_PDF_PAGES


SUPPORTED_EXTENSIONS = {
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
}


def _check(
    name: str,
    status: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "name": name,
        "status": status,
        "message": message,
        "details": details or {},
    }


def _detect_file_type(content: bytes) -> str | None:
    """Identify file type using its actual binary signature."""

    if content.startswith(b"%PDF-"):
        return "pdf"

    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"

    if content.startswith(b"\xff\xd8\xff"):
        return "jpeg"

    if (
        len(content) >= 12
        and content.startswith(b"RIFF")
        and content[8:12] == b"WEBP"
    ):
        return "webp"

    return None


def _extension_matches(extension: str, detected_type: str) -> bool:
    allowed = {
        ".pdf": {"pdf"},
        ".png": {"png"},
        ".jpg": {"jpeg"},
        ".jpeg": {"jpeg"},
        ".webp": {"webp"},
    }

    return detected_type in allowed.get(extension, set())


def verify_file_integrity(
    content: bytes,
    filename: str,
) -> dict[str, Any]:
    """
    Perform initial file integrity checks.

    Returns individual checks and an overall status.
    Does not modify the uploaded file.
    """

    checks = []
    page_count = None
    image_dimensions = None
    detected_type = None

    extension = Path(filename or "").suffix.lower()

    # 1. File size check
    size_bytes = len(content)
    max_size_bytes = MAX_UPLOAD_MB * 1024 * 1024

    if size_bytes == 0:
        checks.append(
            _check(
                "file_size",
                "failed",
                "The uploaded file is empty.",
            )
        )
    elif size_bytes > max_size_bytes:
        checks.append(
            _check(
                "file_size",
                "failed",
                f"File exceeds the {MAX_UPLOAD_MB} MB limit.",
                {
                    "size_bytes": size_bytes,
                    "maximum_bytes": max_size_bytes,
                },
            )
        )
    else:
        checks.append(
            _check(
                "file_size",
                "passed",
                "File size is within the allowed limit.",
                {
                    "size_bytes": size_bytes,
                    "size_mb": round(size_bytes / (1024 * 1024), 3),
                },
            )
        )

    # 2. Extension validation
    if extension not in SUPPORTED_EXTENSIONS:
        checks.append(
            _check(
                "file_extension",
                "failed",
                "Unsupported file extension.",
                {"extension": extension},
            )
        )
    else:
        checks.append(
            _check(
                "file_extension",
                "passed",
                "File extension is supported.",
                {"extension": extension},
            )
        )

    # 3. File signature validation
    detected_type = _detect_file_type(content)

    if detected_type is None:
        checks.append(
            _check(
                "file_signature",
                "failed",
                "File signature is invalid or unsupported.",
            )
        )
    elif not _extension_matches(extension, detected_type):
        checks.append(
            _check(
                "file_signature",
                "failed",
                "File extension does not match its actual file type.",
                {
                    "extension": extension,
                    "detected_type": detected_type,
                },
            )
        )
    else:
        checks.append(
            _check(
                "file_signature",
                "passed",
                "File signature matches its extension.",
                {"detected_type": detected_type},
            )
        )

    # 4. PDF validation
    if detected_type == "pdf":
        try:
            document = fitz.open(
                stream=content,
                filetype="pdf",
            )

            try:
                page_count = len(document)

                if document.is_encrypted:
                    checks.append(
                        _check(
                            "pdf_encryption",
                            "failed",
                            "Password-protected PDFs are not supported.",
                        )
                    )
                else:
                    checks.append(
                        _check(
                            "pdf_encryption",
                            "passed",
                            "PDF is not password-protected.",
                        )
                    )

                if page_count == 0:
                    checks.append(
                        _check(
                            "pdf_page_count",
                            "failed",
                            "PDF contains no pages.",
                            {"page_count": page_count},
                        )
                    )
                elif page_count > MAX_PDF_PAGES:
                    checks.append(
                        _check(
                            "pdf_page_count",
                            "failed",
                            f"PDF exceeds the {MAX_PDF_PAGES}-page limit.",
                            {
                                "page_count": page_count,
                                "maximum_pages": MAX_PDF_PAGES,
                            },
                        )
                    )
                else:
                    checks.append(
                        _check(
                            "pdf_page_count",
                            "passed",
                            "PDF page count is within the allowed limit.",
                            {"page_count": page_count},
                        )
                    )

                if not document.is_encrypted and page_count > 0:
                    checks.append(
                        _check(
                            "file_readability",
                            "passed",
                            "PDF opened and was parsed successfully.",
                        )
                    )
                else:
                    checks.append(
                        _check(
                            "file_readability",
                            "failed",
                            "PDF cannot be processed in its current state.",
                        )
                    )

            finally:
                document.close()

        except Exception as exc:
            checks.append(
                _check(
                    "file_readability",
                    "failed",
                    "PDF is corrupted or could not be parsed.",
                    {"error": str(exc)[:300]},
                )
            )

    # 5. Image validation
    elif detected_type in {"png", "jpeg", "webp"}:
        try:
            with Image.open(io.BytesIO(content)) as image:
                image_format = image.format
                image_dimensions = {
                    "width": image.width,
                    "height": image.height,
                }

                image.verify()

            # Reopen and fully decode the image after verify().
            with Image.open(io.BytesIO(content)) as image:
                image.load()

            expected_format = {
                "png": "PNG",
                "jpeg": "JPEG",
                "webp": "WEBP",
            }[detected_type]

            if image_format != expected_format:
                raise ValueError("Decoded image format does not match signature.")

            checks.append(
                _check(
                    "file_readability",
                    "passed",
                    "Image opened and decoded successfully.",
                    {
                        "format": image_format,
                        **image_dimensions,
                    },
                )
            )

        except Exception as exc:
            checks.append(
                _check(
                    "file_readability",
                    "failed",
                    "Image is corrupted or could not be decoded.",
                    {"error": str(exc)[:300]},
                )
            )

    else:
        checks.append(
            _check(
                "file_readability",
                "not_performed",
                "File decoding was skipped because its type is unsupported.",
            )
        )

    # 6. Overall integrity status
    statuses = [item["status"] for item in checks]

    if "failed" in statuses:
        overall_status = "failed"
    elif "warning" in statuses:
        overall_status = "warning"
    elif "not_performed" in statuses:
        overall_status = "warning"
    else:
        overall_status = "passed"

    return {
        "overall_status": overall_status,
        "filename": filename,
        "file_type": detected_type,
        "file_size_bytes": size_bytes,
        "page_count": page_count,
        "image_dimensions": image_dimensions,
        "checks": checks,
    }
