
import cv2
import numpy as np

from app.services.pages import QUALITY_ZOOM, Page, iter_pages


def _check(name, status, message, details=None):
    return {
        "name": name,
        "status": status,
        "message": message,
        "details": details or {},
    }


def analyze_page(page: Page):
    """Quality checks for one shared page (see app.services.pages)."""
    image = page.quality_image if page.quality_image is not None else page.image
    return {"page": page.number, "checks": _analyze_image(image)}


def _analyze_image(image):
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    height, width = gray.shape

    # 1. Blur detection
    blur_score = float(
        cv2.Laplacian(gray, cv2.CV_64F).var()
    )

    # 2. Resolution
    total_pixels = width * height

    # 3. Brightness
    brightness = float(np.mean(gray))

    # 4. Contrast - compare background with printed content
    background_pixels = gray[gray >= 245]
    foreground_pixels = gray[gray < 245]

    if len(background_pixels) > 0 and len(foreground_pixels) > 0:
        background_level = float(np.median(background_pixels))
        foreground_level = float(np.percentile(foreground_pixels, 90))
        contrast = background_level - foreground_level
    else:
        contrast = 0.0
    # 5. Skew detection
    edges = cv2.Canny(gray, 50, 150)

    lines = cv2.HoughLinesP(
        edges,
        1,
        np.pi / 180,
        threshold=80,
        minLineLength=max(30, width // 5),
        maxLineGap=10
    )

    angles = []

    if lines is not None:
        for line in lines:
            x1, y1, x2, y2 = line[0]

            angle = np.degrees(
                np.arctan2(y2 - y1, x2 - x1)
            )

            if abs(angle) <= 15:
                angles.append(angle)

    skew_angle = (
        float(np.median(angles))
        if angles else 0.0
    )

    # 6. Noise estimation
    median = cv2.medianBlur(gray, 3)

    noise_score = float(
        np.mean(cv2.absdiff(gray, median))
    )

    checks = []

    # Blur
    checks.append(_check(
        "blur",
        "passed" if blur_score >= 50 else "warning",
        "Image sharpness is acceptable."
        if blur_score >= 50
        else "Image may be blurred or out of focus.",
        {"laplacian_variance": round(blur_score, 2)}
    ))

    # Resolution
    checks.append(_check(
        "resolution",
        "passed" if total_pixels >= 500000 else "warning",
        "Image resolution is acceptable."
        if total_pixels >= 500000
        else "Image resolution is low.",
        {
            "width": width,
            "height": height,
            "total_pixels": total_pixels
        }
    ))

    # Brightness
    checks.append(_check(
        "brightness",
        "passed" if 50 <= brightness <= 254.5 else "warning",
        "Brightness is acceptable."
        if 50 <= brightness <= 254.5
        else "Image may be too dark or too bright.",
        {"mean_brightness": round(brightness, 2)}
    ))

    # Contrast
    checks.append(_check(
        "contrast",
        "passed" if contrast >= 30 else "warning",
        "Contrast is acceptable."
        if contrast >= 30
        else "Image may have insufficient contrast.",
        {"contrast_score": round(contrast, 2)}
    ))

    # Skew
    checks.append(_check(
        "skew",
        "passed" if abs(skew_angle) <= 5 else "warning",
        "Document alignment is acceptable."
        if abs(skew_angle) <= 5
        else "Document may be tilted.",
        {"estimated_angle_degrees": round(skew_angle, 2)}
    ))

    # Noise
    checks.append(_check(
        "noise",
        "passed" if noise_score <= 15 else "warning",
        "Image noise is acceptable."
        if noise_score <= 15
        else "Image may contain excessive noise.",
        {"noise_score": round(noise_score, 2)}
    ))

    return checks


def summarize_quality(page_results):
    if not page_results:
        raise ValueError("No pages or images found.")

    all_checks = [
        check
        for page in page_results
        for check in page["checks"]
    ]

    passed = sum(
        check["status"] == "passed"
        for check in all_checks
    )

    total = len(all_checks)

    score = round(
        (passed / total) * 100, 2
    ) if total else 0

    warnings = [
        check["message"]
        for check in all_checks
        if check["status"] == "warning"
    ]

    return {
        "overall_status": "passed" if not warnings else "warning",
        "quality_score": score,
        "pages_analyzed": len(page_results),
        "total_checks": total,
        "passed_checks": passed,
        "warning_count": len(warnings),
        "pages": page_results,
        "warnings": warnings
    }


def quality_error(exc):
    return {
        "overall_status": "error",
        "quality_score": 0,
        "pages_analyzed": 0,
        "total_checks": 0,
        "passed_checks": 0,
        "warning_count": 1,
        "pages": [],
        "warnings": [
            f"Document quality analysis failed: {str(exc)}"
        ]
    }


def verify_document_quality(content: bytes, filename: str):
    try:
        return summarize_quality([
            analyze_page(page)
            for page in iter_pages(content, filename, zoom=QUALITY_ZOOM)
        ])
    except Exception as exc:
        return quality_error(exc)
