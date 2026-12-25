"""Single-pass document analysis.

The PDF is opened once and processed page by page: the 2x render feeds QR
detection and OCR, and a native 1.5x render (what the quality thresholds were
tuned on) feeds the quality check. Only the current page is held in memory.
Previously each module re-opened and re-rendered the whole document, and the
quality and QR checks held every page image in memory at once.
"""

from app.services.ocr import ocr_page, summarize_pages
from app.services.pages import iter_pages
from app.services.verification import quality as quality_module
from app.services.verification import qr_verification as qr_module
from app.services.verification.digital_signature import verify_digital_signatures
from app.services.verification.engine import assemble_preflight
from app.services.verification.tampering import verify_document_tampering


def analyze_document(content: bytes, filename: str, integrity: dict) -> tuple[dict, dict]:
    """
    Run OCR plus the page-image verification checks in one pass.

    `integrity` is the already-computed (non-failed) file integrity result.
    Returns (ocr_result, preflight_report). OCR errors propagate; a failure in a
    verification check is recorded as that module's error and does not stop OCR.
    """
    ocr_pages, quality_pages, qr_payloads = [], [], []
    quality_exc = qr_exc = None

    for page in iter_pages(content, filename, quality_render=True):
        if quality_exc is None:
            try:
                quality_pages.append(quality_module.analyze_page(page))
            except Exception as exc:
                quality_exc = exc
        if qr_exc is None:
            try:
                qr_payloads.append(qr_module.decode_page(page))
            except Exception as exc:
                qr_exc = exc
        ocr_pages.append(ocr_page(page))

    def _quality():
        if quality_exc is not None:
            return quality_module.quality_error(quality_exc)
        try:
            return quality_module.summarize_quality(quality_pages)
        except Exception as exc:
            return quality_module.quality_error(exc)

    def _qr():
        if qr_exc is not None:
            return qr_module.qr_error(qr_exc)
        try:
            return qr_module.summarize_qr(qr_payloads, len(qr_payloads))
        except Exception as exc:
            return qr_module.qr_error(exc)

    preflight = assemble_preflight(
        integrity,
        _quality(),
        verify_document_tampering(content, filename),
        _qr(),
        verify_digital_signatures(content, filename),
    )
    return summarize_pages(ocr_pages), preflight
