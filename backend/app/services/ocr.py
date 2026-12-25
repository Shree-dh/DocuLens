import logging
import re
import shutil
import threading

import cv2
import numpy as np
from PIL import Image

from app.core.config import MAX_PDF_PAGES, OCR_ENGINE, TESSERACT_CMD
from app.services.pages import Page, is_pdf, iter_pages

log = logging.getLogger(__name__)

EMBEDDED_TEXT_CONFIDENCE = 0.92
# Long edge for OCR input. RapidOCR resizes internally, so larger inputs cost time
# without improving recognition on typical document scans.
OCR_MAX_SIDE = 2000
# Mean |gray - median3(gray)| above this is treated as a noisy scan (same
# threshold the quality module uses); only those get the slow NL-means denoise.
NOISE_THRESHOLD = 15.0


def redact_sensitive_text(text: str) -> str:
    """
    Mask 12-digit Aadhaar numbers in OCR text.
    Example: 1234 5678 9012 -> XXXX-XXXX-9012
    """

    pattern = r"(?<!\d)(\d{4})[ -]?(\d{4})[ -]?(\d{4})(?!\d)"

    def replace(match):
        return "XXXX-XXXX-" + match.group(3)

    return re.sub(pattern, replace, text)


# --------------------------------------------------------------------------- #
# Preprocessing
# --------------------------------------------------------------------------- #

def _to_bgr(image) -> np.ndarray:
    if isinstance(image, Image.Image):
        return cv2.cvtColor(np.asarray(image.convert("RGB")), cv2.COLOR_RGB2BGR)
    return image


def preprocess_array(bgr: np.ndarray) -> np.ndarray:
    """Downscale, grayscale and contrast-equalise; denoise only noisy scans."""
    height, width = bgr.shape[:2]
    scale = OCR_MAX_SIDE / max(height, width)
    if scale < 1:
        bgr = cv2.resize(bgr, (round(width * scale), round(height * scale)), interpolation=cv2.INTER_AREA)

    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    noise = float(np.mean(cv2.absdiff(gray, cv2.medianBlur(gray, 3))))
    if noise > NOISE_THRESHOLD:
        gray = cv2.fastNlMeansDenoising(gray, None, 8, 7, 21)

    gray = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(8, 8)).apply(gray)
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)


def preprocess(image: Image.Image) -> Image.Image:
    """PIL wrapper kept for callers that pass PIL images."""
    from PIL import ImageOps

    image = ImageOps.exif_transpose(image)
    out = preprocess_array(_to_bgr(image))
    return Image.fromarray(cv2.cvtColor(out, cv2.COLOR_BGR2RGB))


# --------------------------------------------------------------------------- #
# Engines
# --------------------------------------------------------------------------- #

_rapid_engine = None
_rapid_error: Exception | None = None
_rapid_lock = threading.Lock()


def _get_rapidocr():
    """One RapidOCR instance per process; model loading happens once."""
    global _rapid_engine, _rapid_error
    if _rapid_engine is None and _rapid_error is None:
        with _rapid_lock:
            if _rapid_engine is None and _rapid_error is None:
                try:
                    from rapidocr import RapidOCR
                    _rapid_engine = RapidOCR()
                except Exception as exc:  # missing package/model, onnxruntime issue
                    _rapid_error = exc
                    log.warning("RapidOCR unavailable: %s", exc)
    if _rapid_engine is None:
        raise RuntimeError(f"RapidOCR is unavailable: {_rapid_error}")
    return _rapid_engine


def _norm_box(xs, ys, width: int, height: int) -> list[float]:
    """Pixel extents -> [x0, y0, x1, y1] as fractions of the image (0-1)."""
    clamp = lambda v: min(1.0, max(0.0, float(v)))
    return [
        round(clamp(min(xs) / width), 4),
        round(clamp(min(ys) / height), 4),
        round(clamp(max(xs) / width), 4),
        round(clamp(max(ys) / height), 4),
    ]


def _run_rapidocr(bgr: np.ndarray) -> tuple[str, float, list[dict]]:
    engine = _get_rapidocr()
    # Serialise calls: onnxruntime already uses all cores for one image, and
    # RapidOCR's pipeline objects are not documented as thread-safe.
    with _rapid_lock:
        output = engine(bgr)
    if isinstance(output, tuple):
        output = output[0]

    lines = list(getattr(output, "txts", None) or [])
    scores = list(getattr(output, "scores", None) or [])
    boxes = getattr(output, "boxes", None)
    boxes = [] if boxes is None else list(boxes)
    height, width = bgr.shape[:2]

    texts, confidences, positioned = [], [], []
    for index, line in enumerate(lines):
        if line and str(line).strip():
            texts.append(str(line).strip())
            if index < len(scores):
                try:
                    confidences.append(float(scores[index]))
                except (TypeError, ValueError):
                    pass
            if index < len(boxes):
                try:
                    corners = np.asarray(boxes[index], dtype=float).reshape(-1, 2)
                    positioned.append({
                        "text": str(line).strip(),
                        "box": _norm_box(corners[:, 0], corners[:, 1], width, height),
                    })
                except (TypeError, ValueError):
                    pass
    if not texts:
        return "", 0.0, []
    confidence = sum(confidences) / len(confidences) if confidences else 0.5
    return "\n".join(texts), confidence, positioned


def _tesseract_available() -> bool:
    return bool(TESSERACT_CMD) or shutil.which("tesseract") is not None


def _run_tesseract(bgr: np.ndarray) -> tuple[str, float, list[dict]]:
    import pytesseract

    if TESSERACT_CMD:
        pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    data = pytesseract.image_to_data(rgb, output_type=pytesseract.Output.DICT)

    height, width = bgr.shape[:2]
    lines: dict[tuple, dict] = {}
    confidences = []
    for i, word in enumerate(data["text"]):
        word = (word or "").strip()
        conf = float(data["conf"][i])
        if not word or conf < 0:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        entry = lines.setdefault(key, {"words": [], "xs": [], "ys": []})
        entry["words"].append(word)
        left, top = data["left"][i], data["top"][i]
        entry["xs"] += [left, left + data["width"][i]]
        entry["ys"] += [top, top + data["height"][i]]
        confidences.append(conf / 100)
    positioned = [
        {"text": " ".join(e["words"]), "box": _norm_box(e["xs"], e["ys"], width, height)}
        for e in lines.values()
    ]
    text = "\n".join(line["text"] for line in positioned)
    return text, (sum(confidences) / len(confidences) if confidences else 0.0), positioned


def _engine_order() -> list[str]:
    if OCR_ENGINE == "rapidocr":
        return ["rapidocr"]
    if OCR_ENGINE == "tesseract":
        return ["tesseract"]
    if OCR_ENGINE == "auto":
        return ["rapidocr", "tesseract"]
    raise RuntimeError(f"Unsupported OCR engine: {OCR_ENGINE}. Use auto, rapidocr or tesseract.")


def ocr_array(bgr: np.ndarray) -> tuple[str, float, str]:
    """OCR one preprocessed BGR image -> (text, confidence, engine)."""
    text, confidence, engine, _ = ocr_array_with_lines(bgr)
    return text, confidence, engine


def ocr_array_with_lines(bgr: np.ndarray) -> tuple[str, float, str, list[dict]]:
    """
    OCR one preprocessed BGR image, also returning each line's position.

    In auto mode RapidOCR runs first; Tesseract is used only if RapidOCR is
    unavailable or errors. A page with no readable text returns ("", 0.0, engine)
    instead of raising, so one blank page doesn't fail a whole document.
    """
    errors = []
    for name in _engine_order():
        try:
            if name == "rapidocr":
                text, conf, lines = _run_rapidocr(bgr)
                return text, conf, "RapidOCR", lines
            if not _tesseract_available():
                raise RuntimeError("Tesseract executable not found (set TESSERACT_CMD).")
            text, conf, lines = _run_tesseract(bgr)
            return text, conf, "Tesseract", lines
        except Exception as exc:
            errors.append(f"{name}: {exc}")
            log.warning("OCR engine %s failed: %s", name, exc)
    raise RuntimeError("OCR failed. " + "; ".join(errors))


def _ocr_image(image: Image.Image) -> tuple[str, float, str]:
    """Backward-compatible PIL entry point."""
    return ocr_array(_to_bgr(image))


def warm_up() -> None:
    """Load the OCR model at startup so the first upload doesn't pay for it."""
    if "rapidocr" not in _engine_order():
        return
    try:
        _run_rapidocr(np.full((64, 256, 3), 255, dtype=np.uint8))
    except Exception as exc:
        log.warning("OCR warm-up skipped: %s", exc)


# --------------------------------------------------------------------------- #
# Document-level
# --------------------------------------------------------------------------- #

def ocr_page(page: Page) -> dict:
    """Text for one shared page render: embedded PDF text if present, else OCR."""
    if page.has_embedded_text:
        return {"page": page.number, "text": page.embedded_text,
                "confidence": EMBEDDED_TEXT_CONFIDENCE, "engine": "Embedded PDF text",
                "lines": page.text_lines}
    # Preprocessing only rescales uniformly, so positions as fractions of the
    # preprocessed image are also fractions of the original page.
    text, confidence, engine, lines = ocr_array_with_lines(preprocess_array(page.image))
    return {"page": page.number, "text": text, "confidence": confidence, "engine": engine,
            "lines": lines}


def summarize_pages(pages: list[dict]) -> dict:
    confidences = [p["confidence"] for p in pages]
    return {
        "pages": pages,
        "page_count": len(pages),
        "raw_text": "\n\n".join(p["text"] for p in pages),
        "ocr_confidence": sum(confidences) / len(confidences) if confidences else 0,
        "engines": sorted({p["engine"] for p in pages}),
    }


def check_pdf_limits(content: bytes) -> None:
    import fitz

    with fitz.open(stream=content, filetype="pdf") as doc:
        if doc.is_encrypted:
            raise ValueError("Password-protected PDFs are not supported.")
        if len(doc) > MAX_PDF_PAGES:
            raise ValueError(f"PDF exceeds the {MAX_PDF_PAGES}-page processing limit.")


def process_file(content: bytes, filename: str, content_type: str = "") -> dict:
    if is_pdf(content, filename):
        check_pdf_limits(content)
    return summarize_pages([ocr_page(page) for page in iter_pages(content, filename)])
