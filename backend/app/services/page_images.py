"""Render one page of a stored original as a PNG for the review screen.

Field locations are saved as fractions of the page (0-1), so the viewer can
draw them on this image whatever size it is rendered at.
"""

import io

import fitz
from PIL import Image, ImageOps

from app.services.pages import is_pdf

VIEW_MAX_SIDE = 1600


def page_count(content: bytes, filename: str = "") -> int:
    if is_pdf(content, filename):
        with fitz.open(stream=content, filetype="pdf") as doc:
            return len(doc)
    return 1


def render_page_png(content: bytes, filename: str, page_number: int) -> bytes:
    """PNG of page `page_number` (1-based); raises IndexError if out of range."""
    if is_pdf(content, filename):
        with fitz.open(stream=content, filetype="pdf") as doc:
            if not 1 <= page_number <= len(doc):
                raise IndexError("Page out of range.")
            page = doc[page_number - 1]
            zoom = VIEW_MAX_SIDE / max(page.rect.width, page.rect.height)
            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
            return pix.tobytes("png")

    if page_number != 1:
        raise IndexError("Page out of range.")
    with Image.open(io.BytesIO(content)) as image:
        # Same orientation the OCR saw, so field boxes line up.
        image = ImageOps.exif_transpose(image).convert("RGB")
    image.thumbnail((VIEW_MAX_SIDE, VIEW_MAX_SIDE))
    out = io.BytesIO()
    image.save(out, "PNG", optimize=False)
    return out.getvalue()
