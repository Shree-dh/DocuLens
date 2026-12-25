"""Single-pass page access shared by OCR and the image-based verification checks.

A PDF is opened once and each page is rendered once. Pages are yielded one at a
time, so only one rendered page is held in memory, whatever the page count.
"""

import io
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

import cv2
import fitz
import numpy as np
from PIL import Image, ImageOps

# Render scale for scanned/QR work (same as the previous OCR and QR renders).
RENDER_ZOOM = 2.0
# The quality thresholds were tuned on native 1.5x renders; downscaling the 2x
# render softens thin text and shifts the contrast/blur scores, so PDFs get a
# second, cheaper native render for quality only.
QUALITY_ZOOM = 1.5
# Pages with at least this much embedded text are treated as digital text pages.
MIN_EMBEDDED_TEXT_CHARS = 35


@dataclass
class Page:
    number: int
    image: np.ndarray  # BGR, uint8
    embedded_text: str = ""
    zoom: float = 1.0  # render scale relative to PDF points; 1.0 for uploaded images
    quality_image: np.ndarray | None = None  # native QUALITY_ZOOM render (PDF only)
    # Embedded text lines with positions as fractions of the page (PDF only).
    text_lines: list = field(default_factory=list)

    @property
    def has_embedded_text(self) -> bool:
        return len(self.embedded_text) >= MIN_EMBEDDED_TEXT_CHARS


def is_pdf(content: bytes, filename: str = "") -> bool:
    return content[:5] == b"%PDF-" or Path(filename or "").suffix.lower() == ".pdf"


def _pixmap_to_bgr(pix: "fitz.Pixmap") -> np.ndarray:
    # Read raw samples directly instead of encoding to PNG and decoding again.
    array = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    if pix.n == 1:
        return cv2.cvtColor(array, cv2.COLOR_GRAY2BGR)
    return cv2.cvtColor(array[:, :, :3], cv2.COLOR_RGB2BGR)


def _embedded_lines(pdf_page) -> list[dict]:
    width, height = pdf_page.rect.width, pdf_page.rect.height
    lines = []
    for block in pdf_page.get_text("dict").get("blocks", []):
        for line in block.get("lines", []):
            text = "".join(span.get("text", "") for span in line.get("spans", [])).strip()
            if not text:
                continue
            x0, y0, x1, y1 = line["bbox"]
            lines.append({
                "text": text,
                "box": [
                    round(max(0.0, x0 / width), 4), round(max(0.0, y0 / height), 4),
                    round(min(1.0, x1 / width), 4), round(min(1.0, y1 / height), 4),
                ],
            })
    return lines


def iter_pages(
    content: bytes,
    filename: str = "",
    zoom: float = RENDER_ZOOM,
    quality_render: bool = False,
) -> Iterator[Page]:
    if is_pdf(content, filename):
        document = fitz.open(stream=content, filetype="pdf")
        try:
            for index, pdf_page in enumerate(document):
                text = pdf_page.get_text("text").strip()
                pix = pdf_page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
                quality_image = None
                if quality_render and zoom != QUALITY_ZOOM:
                    qpix = pdf_page.get_pixmap(matrix=fitz.Matrix(QUALITY_ZOOM, QUALITY_ZOOM), alpha=False)
                    quality_image = _pixmap_to_bgr(qpix)
                text_lines = _embedded_lines(pdf_page) if len(text) >= MIN_EMBEDDED_TEXT_CHARS else []
                yield Page(index + 1, _pixmap_to_bgr(pix), text, zoom, quality_image, text_lines)
        finally:
            document.close()
    else:
        with Image.open(io.BytesIO(content)) as image:
            rgb = ImageOps.exif_transpose(image).convert("RGB")
        yield Page(1, cv2.cvtColor(np.asarray(rgb), cv2.COLOR_RGB2BGR))
