
from app.services.verification.file_integrity import verify_file_integrity
from app.services.verification.quality import verify_document_quality
from app.services.verification.completeness import verify_completeness
from app.services.verification.field_validation import verify_fields
from app.services.verification.tampering import verify_document_tampering
from app.services.verification.qr_verification import verify_qr_codes
from app.services.verification.digital_signature import verify_digital_signatures


ENGINE_NAME = "ExtractIQ Intelligent Document Verification Engine"
ENGINE_VERSION = "1.0.0"


def _not_performed():
    return {"overall_status": "not_performed", "checks": []}


def integrity_failed_report(integrity) -> dict:
    return {
        "engine": ENGINE_NAME,
        "engine_version": ENGINE_VERSION,
        "overall_status": "failed",
        "recommendation": "request_reupload",
        "modules": {
            "file_integrity": integrity,
            "document_quality": _not_performed(),
            "completeness": _not_performed(),
            "field_validation": _not_performed(),
            "tampering": _not_performed(),
            "qr_verification": _not_performed(),
            "digital_signature": _not_performed(),
        },
    }


def run_preflight(content: bytes, filename: str) -> dict:
    integrity = verify_file_integrity(content, filename)

    if integrity["overall_status"] == "failed":
        return integrity_failed_report(integrity)

    quality = verify_document_quality(content, filename)
    tampering = verify_document_tampering(content, filename)
    qr_verification = verify_qr_codes(content, filename)
    digital_signature = verify_digital_signatures(content, filename)

    return assemble_preflight(
        integrity, quality, tampering, qr_verification, digital_signature
    )


def assemble_preflight(
    integrity, quality, tampering, qr_verification, digital_signature
) -> dict:
    """Combine module results into the preflight report (no file work here)."""
    warning_found = (
        integrity["overall_status"] != "passed"
        or quality["overall_status"] != "passed"
        or tampering["overall_status"] in ("warning", "failed", "error")
        or qr_verification["overall_status"] in ("warning", "error")
        or digital_signature["overall_status"] in (
            "warning",
            "failed",
            "error",
        )
    )

    return {
        "engine": ENGINE_NAME,
        "engine_version": ENGINE_VERSION,
        "overall_status": "warning" if warning_found else "passed",
        "recommendation": "manual_review" if warning_found else "proceed_to_review",
        "modules": {
            "file_integrity": integrity,
            "document_quality": quality,
            "completeness": _not_performed(),
            "field_validation": _not_performed(),
            "tampering": tampering,
            "qr_verification": qr_verification,
            "digital_signature": digital_signature,
        },
    }


def run_verification(
    content,
    filename,
    doc_type=None,
    fields=None,
    preflight=None,
):
    verification = preflight or run_preflight(content, filename)

    if verification["modules"]["file_integrity"]["overall_status"] == "failed":
        return verification

    if doc_type is not None and fields is not None:
        completeness = verify_completeness(doc_type, fields)
    else:
        completeness = _not_performed()

    if fields is not None:
        field_validation = verify_fields(fields)
    else:
        field_validation = _not_performed()

    verification["modules"]["completeness"] = completeness
    verification["modules"]["field_validation"] = field_validation

    tampering = verification["modules"].get("tampering", _not_performed())
    qr_verification = verification["modules"].get(
        "qr_verification",
        _not_performed(),
    )
    digital_signature = verification["modules"].get(
        "digital_signature",
        _not_performed(),
    )

    verification["modules"]["tampering"] = tampering
    verification["modules"]["qr_verification"] = qr_verification
    verification["modules"]["digital_signature"] = digital_signature

    integrity_status = verification["modules"]["file_integrity"]["overall_status"]
    quality_status = verification["modules"]["document_quality"]["overall_status"]
    tampering_status = tampering["overall_status"]
    qr_status = qr_verification["overall_status"]
    digital_signature_status = digital_signature["overall_status"]

    warning_found = (
        integrity_status != "passed"
        or quality_status != "passed"
        or tampering_status in ("warning", "failed", "error")
        or qr_status in ("warning", "error")
        or digital_signature_status in ("warning", "failed", "error")
        or completeness["overall_status"] in ("warning", "incomplete", "error")
        or field_validation["overall_status"] in ("warning", "failed", "error")
    )

    verification["overall_status"] = "warning" if warning_found else "passed"
    verification["recommendation"] = (
        "manual_review" if warning_found else "proceed_to_review"
    )

    return verification
