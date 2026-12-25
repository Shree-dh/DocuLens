import re
import fitz

from datetime import datetime
from pathlib import Path


def _check(name, status, message, details=None):
    return {
        "name": name,
        "status": status,
        "message": message,
        "details": details or {},
    }


def _parse_pdf_date(value):
    if not value:
        return None

    match = re.search(r"D:(\d{4}(?:\d{2}){0,5})", str(value))

    if not match:
        return None

    date_value = match.group(1).ljust(14, "0")

    try:
        return datetime.strptime(date_value[:14], "%Y%m%d%H%M%S")
    except ValueError:
        return None


def verify_document_tampering(content: bytes, filename: str) -> dict:
    """
    Detect basic PDF tampering indicators.

    These checks identify anomalies and do not prove document forgery.
    """

    if Path(filename or "").suffix.lower() != ".pdf":
        return {
            "overall_status": "not_performed",
            "checks": [],
        }

    checks = []

    try:
        document = fitz.open(stream=content, filetype="pdf")

        try:
            # 1. PDF revision history
            revision_count = getattr(document, "version_count", None)

            if revision_count is not None:
                if revision_count > 1:
                    checks.append(
                        _check(
                            "pdf_revision_history",
                            "warning",
                            "Multiple PDF revisions were detected.",
                            {"revision_count": revision_count},
                        )
                    )
                else:
                    checks.append(
                        _check(
                            "pdf_revision_history",
                            "passed",
                            "No additional PDF revisions were detected.",
                            {"revision_count": revision_count},
                        )
                    )
            else:
                checks.append(
                    _check(
                        "pdf_revision_history",
                        "not_performed",
                        "PDF revision history is unavailable.",
                    )
                )

            # 2. PDF repair status
            repaired = bool(getattr(document, "is_repaired", False))

            if repaired:
                checks.append(
                    _check(
                        "pdf_structure",
                        "warning",
                        "PDF required structural repair when opened.",
                    )
                )
            else:
                checks.append(
                    _check(
                        "pdf_structure",
                        "passed",
                        "PDF opened without structural repair.",
                    )
                )

            # 3. Metadata date consistency
            metadata = document.metadata or {}

            creation_date = _parse_pdf_date(
                metadata.get("creationDate")
            )
            modification_date = _parse_pdf_date(
                metadata.get("modDate")
            )

            if creation_date and modification_date:
                if modification_date < creation_date:
                    checks.append(
                        _check(
                            "pdf_metadata_dates",
                            "warning",
                            "PDF modification date is earlier than its creation date.",
                        )
                    )
                else:
                    checks.append(
                        _check(
                            "pdf_metadata_dates",
                            "passed",
                            "PDF creation and modification dates are consistent.",
                        )
                    )
            else:
                checks.append(
                    _check(
                        "pdf_metadata_dates",
                        "not_performed",
                        "Comparable PDF creation and modification dates are unavailable.",
                    )
                )

            # 4. Active content indicators
            indicators = set()

            action_pattern = re.compile(
                r"/(?:JavaScript|JS|Launch)\b"
            )

            for xref in range(1, document.xref_length()):
                try:
                    object_text = document.xref_object(
                        xref,
                        compressed=False,
                    )
                except Exception:
                    continue

                for match in action_pattern.findall(object_text):
                    indicators.add(match)

            if indicators:
                checks.append(
                    _check(
                        "pdf_active_content",
                        "warning",
                        "Potentially active PDF content was detected.",
                        {"indicators": sorted(indicators)},
                    )
                )
            else:
                checks.append(
                    _check(
                        "pdf_active_content",
                        "passed",
                        "No recognized active-content indicators were detected.",
                    )
                )

        finally:
            document.close()

    except Exception as exc:
        return {
            "overall_status": "warning",
            "checks": [
                _check(
                    "pdf_tampering_scan",
                    "warning",
                    "PDF tampering checks could not be completed.",
                    {"error": type(exc).__name__},
                )
            ],
        }

    statuses = [item["status"] for item in checks]

    overall_status = (
        "warning"
        if any(status in ("warning", "failed", "error") for status in statuses)
        else "passed"
    )

    return {
        "overall_status": overall_status,
        "checks": checks,
    }
