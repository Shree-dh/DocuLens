
import io

import fitz

from pyhanko.pdf_utils.reader import PdfFileReader
from pyhanko.sign.validation import validate_pdf_signature


def _not_performed(status="not_applicable", message=""):
    return {
        "overall_status": status,
        "signatures_found": 0,
        "checks": [
            {
                "name": "digital_signature",
                "status": status,
                "message": message,
            }
        ],
        "signatures": [],
    }


def verify_digital_signatures(content: bytes, filename: str) -> dict:
    """
    Inspect digital signatures embedded in a PDF.

    Cryptographic validity, certificate trust and revocation
    are reported separately.

    No external trust roots or revocation services are assumed.
    """

    if not filename.lower().endswith(".pdf"):
        return _not_performed(
            "not_applicable",
            "Digital signature verification is currently supported for PDFs only.",
        )

    if not content:
        return _not_performed(
            "error",
            "The uploaded file is empty.",
        )

    try:
        with fitz.open(stream=content, filetype="pdf") as document:
            if not document.is_pdf:
                return _not_performed(
                    "error",
                    "The uploaded file is not a valid PDF.",
                )

        reader = PdfFileReader(io.BytesIO(content))
        embedded_signatures = reader.embedded_signatures

        if not embedded_signatures:
            return _not_performed(
                "not_detected",
                "No embedded digital signatures were detected.",
            )

        signature_results = []
        warning_found = False
        failure_found = False

        for index, embedded_sig in enumerate(embedded_signatures, start=1):
            try:
                status = validate_pdf_signature(embedded_sig)

                intact = bool(getattr(status, "intact", False))
                cryptographically_valid = bool(
                    getattr(status, "valid", False)
                )

                cryptographic_status = (
                    "valid"
                    if intact and cryptographically_valid
                    else "invalid"
                )

                trusted = bool(getattr(status, "trusted", False))
                revoked = bool(getattr(status, "revoked", False))

                # No trust roots or revocation services are configured here.
                # Therefore, false values must not be interpreted as proof
                # that a certificate is untrusted or not revoked.
                certificate_trust = "not_checked"
                revocation_status = "not_checked"

                modification_level = getattr(
                    status, "modification_level", None
                )

                docmdp_ok = getattr(status, "docmdp_ok", None)

                coverage = getattr(status, "coverage", None)

                if revoked:
                    revocation_status = "revoked"
                    certificate_trust = "untrusted"
                elif trusted:
                    certificate_trust = "trusted"

                if cryptographic_status == "invalid":
                    failure_found = True
                elif (
                    certificate_trust != "trusted"
                    or docmdp_ok is False
                ):
                    warning_found = True

                signer_certificate = getattr(
                    embedded_sig, "signer_cert", None
                )

                signer_subject = None

                if signer_certificate is not None:
                    try:
                        signer_subject = (
                            signer_certificate.subject.human_friendly
                        )
                    except Exception:
                        signer_subject = None

                signature_results.append(
                    {
                        "signature_number": index,
                        "field_name": getattr(
                            embedded_sig, "field_name", None
                        ),
                        "signer": signer_subject,
                        "cryptographic_validity": cryptographic_status,
                        "document_integrity": (
                            "valid" if intact else "invalid"
                        ),
                        "certificate_trust": certificate_trust,
                        "revocation_status": revocation_status,
                        "modification_level": (
                            str(modification_level)
                            if modification_level is not None
                            else None
                        ),
                        "modification_policy": (
                            "compliant"
                            if docmdp_ok is True
                            else "non_compliant"
                            if docmdp_ok is False
                            else "not_available"
                        ),
                        "signature_coverage": (
                            str(coverage) if coverage is not None else None
                        ),
                        "signer_reported_time": (
                            status.signer_reported_dt.isoformat()
                            if getattr(status, "signer_reported_dt", None)
                            else None
                        ),
                    }
                )

            except Exception as exc:
                failure_found = True

                signature_results.append(
                    {
                        "signature_number": index,
                        "cryptographic_validity": "error",
                        "document_integrity": "not_checked",
                        "certificate_trust": "not_checked",
                        "revocation_status": "not_checked",
                        "error": str(exc),
                    }
                )

        if failure_found:
            overall_status = "warning"
        elif warning_found:
            overall_status = "warning"
        else:
            overall_status = "passed"

        return {
            "overall_status": overall_status,
            "signatures_found": len(embedded_signatures),
            "trust_validation_configured": False,
            "revocation_check_configured": False,
            "checks": [
                {
                    "name": "signature_detection",
                    "status": "passed",
                    "message": (
                        f"Detected {len(embedded_signatures)} "
                        "embedded digital signature(s)."
                    ),
                },
                {
                    "name": "cryptographic_validation",
                    "status": (
                        "warning" if warning_found or failure_found else "passed"
                    ),
                    "message": (
                        "Cryptographic validation was performed. "
                        "Certificate trust and revocation require "
                        "a configured validation context."
                    ),
                },
            ],
            "signatures": signature_results,
        }

    except Exception as exc:
        return {
            "overall_status": "error",
            "signatures_found": 0,
            "checks": [
                {
                    "name": "digital_signature",
                    "status": "error",
                    "message": "Digital signature inspection failed.",
                    "details": {
                        "error": str(exc),
                    },
                }
            ],
            "signatures": [],
        }
