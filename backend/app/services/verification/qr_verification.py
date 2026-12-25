
import json
import re
import ipaddress

from urllib.parse import urlparse

import cv2

from app.services.pages import Page, iter_pages


def _check(name, status, message, details=None):
    return {
        "name": name,
        "status": status,
        "message": message,
        "details": details or {},
    }


def _inspect_payload(payload: str):
    """Inspect QR content without opening URLs or making network requests."""

    if not payload or not payload.strip():
        return {
            "payload_type": "empty",
            "status": "warning",
            "message": "QR code contains no readable payload.",
        }

    value = payload.strip()

    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", value):
        parsed = urlparse(value)

        if parsed.scheme.lower() not in ("http", "https"):
            return {
                "payload_type": "url",
                "status": "warning",
                "message": "QR code uses an unsupported URL scheme.",
            }

        if not parsed.hostname:
            return {
                "payload_type": "url",
                "status": "warning",
                "message": "QR code contains an invalid URL.",
            }

        if parsed.username or parsed.password:
            return {
                "payload_type": "url",
                "status": "warning",
                "message": "QR URL contains embedded credentials.",
            }

        hostname = parsed.hostname.lower()

        if hostname in ("localhost",) or hostname.endswith(".localhost"):
            return {
                "payload_type": "url",
                "status": "warning",
                "message": "QR URL points to a local hostname.",
            }

        try:
            address = ipaddress.ip_address(hostname)

            if not address.is_global:
                return {
                    "payload_type": "url",
                    "status": "warning",
                    "message": "QR URL points to a non-public IP address.",
                }
        except ValueError:
            pass

        return {
            "payload_type": "url",
            "status": "passed",
            "message": "QR contains a syntactically valid HTTP or HTTPS URL.",
            "url": value,
        }

    if value.startswith("www."):
        return {
            "payload_type": "possible_url",
            "status": "warning",
            "message": "QR contains a URL without an explicit scheme.",
        }

    try:
        parsed_json = json.loads(value)

        return {
            "payload_type": "json",
            "status": "passed",
            "message": "QR contains valid JSON data.",
            "json_keys": (
                list(parsed_json.keys())
                if isinstance(parsed_json, dict)
                else []
            ),
        }
    except (json.JSONDecodeError, TypeError):
        pass

    return {
        "payload_type": "text",
        "status": "passed",
        "message": "QR contains readable text data.",
    }


def _decode_qr(image):
    """Detect and decode QR codes using OpenCV."""

    detector = cv2.QRCodeDetector()

    try:
        result = detector.detectAndDecodeMulti(image)

        if len(result) == 4:
            success, decoded, points, _ = result

            if success and decoded is not None:
                return [
                    value.strip()
                    for value in decoded
                    if value and value.strip()
                ]
    except cv2.error:
        pass

    try:
        decoded, points, _ = detector.detectAndDecode(image)

        if decoded and decoded.strip():
            return [decoded.strip()]
    except cv2.error:
        pass

    return []


def decode_page(page: Page):
    """QR payloads found on one shared page render."""
    return page.number, _decode_qr(page.image)


def summarize_qr(page_payloads, pages_scanned: int) -> dict:
    if pages_scanned == 0:
        raise ValueError("No pages or images found.")

    detected_codes = []
    warnings = []

    for page_number, payloads in page_payloads:

        for index, payload in enumerate(payloads, start=1):
            inspection = _inspect_payload(payload)

            code_result = {
                "page": page_number,
                "qr_index": index,
                "payload_type": inspection["payload_type"],
                "status": inspection["status"],
                "message": inspection["message"],
            }

            # Do not expose the complete QR payload in routine reports.
            if inspection.get("url"):
                parsed = urlparse(inspection["url"])
                code_result["url_host"] = parsed.hostname

            if inspection.get("json_keys"):
                code_result["json_keys"] = inspection["json_keys"]

            detected_codes.append(code_result)

            if inspection["status"] == "warning":
                warnings.append(inspection["message"])

    if not detected_codes:
        return {
            "overall_status": "not_detected",
            "qr_codes_found": 0,
            "pages_scanned": pages_scanned,
            "issuer_verified": False,
            "checks": [
                _check(
                    "qr_detection",
                    "not_detected",
                    "No QR codes were detected in the document.",
                )
            ],
            "codes": [],
        }

    warning_found = bool(warnings)

    return {
        "overall_status": "warning" if warning_found else "passed",
        "qr_codes_found": len(detected_codes),
        "pages_scanned": pages_scanned,
        "issuer_verified": False,
        "checks": [
            _check(
                "qr_detection",
                "passed",
                f"Detected {len(detected_codes)} QR code(s).",
                {"qr_codes_found": len(detected_codes)},
            ),
            _check(
                "qr_payload_inspection",
                "warning" if warning_found else "passed",
                "Some QR payloads need review."
                if warning_found
                else "QR payloads passed basic structural inspection.",
            ),
        ],
        "codes": detected_codes,
        "warnings": warnings,
    }


def qr_error(exc) -> dict:
    return {
        "overall_status": "error",
        "qr_codes_found": 0,
        "pages_scanned": 0,
        "issuer_verified": False,
        "checks": [
            _check(
                "qr_verification",
                "error",
                "QR analysis could not be completed.",
                {"error": type(exc).__name__},
            )
        ],
        "codes": [],
    }


def verify_qr_codes(content: bytes, filename: str) -> dict:
    """
    Detect and inspect QR codes in PDF and image documents.

    This module does not contact issuers or verify document authenticity.
    """

    try:
        page_payloads = [decode_page(page) for page in iter_pages(content, filename)]
        return summarize_qr(page_payloads, len(page_payloads))
    except Exception as exc:
        return qr_error(exc)
