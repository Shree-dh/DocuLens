
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from app.services.id_checks import PAN_HOLDER_TYPES


def _get_value(field):
    """Read a field value from the existing OCR field structure."""
    if isinstance(field, dict):
        return field.get("value")
    return field


def _check(name, status, message):
    return {
        "name": name,
        "status": status,
        "message": message,
    }


def _validate_pan(value):
    value = str(value).strip().upper()

    if re.fullmatch(r"[A-Z]{5}[0-9]{4}[A-Z]", value):
        return "passed", "PAN format is valid."

    return "failed", "PAN format is invalid."


def _validate_ifsc(value):
    value = str(value).strip().upper()

    if re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", value):
        return "passed", "IFSC format is valid."

    return "failed", "IFSC format is invalid."


def _validate_aadhaar_last4(value):
    value = str(value).strip()

    if re.fullmatch(r"(?:X{4}-X{4}-)?[0-9]{4}", value, re.I):
        return "passed", "Masked Aadhaar last four digits have a valid format."

    return "failed", "Masked Aadhaar last four digits have an invalid format."


DATE_FORMATS = (
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d.%m.%Y",
    "%d/%m/%y",
    "%d-%m-%y",
    "%d.%m.%y",
)


def _parse_date(value):
    value = str(value).strip()
    for date_format in DATE_FORMATS:
        try:
            return datetime.strptime(value, date_format).date()
        except ValueError:
            continue
    return None


def _validate_date_of_birth(value, today=None):
    born = _parse_date(value)

    if born is None:
        return "failed", "Date of birth is invalid or uses an unsupported format."

    today = today or date.today()

    if born > today:
        return "failed", "Date of birth is in the future, so it was probably misread."

    age = today.year - born.year - ((today.month, today.day) < (born.month, born.day))

    if age < 18:
        return "warning", f"Applicant would be {age}, under 18. Check the date of birth."

    if age > 100:
        return "warning", f"Applicant would be {age}. Check the date of birth."

    return "passed", f"Date of birth is valid (age {age})."


def _validate_date(value):
    value = str(value).strip()

    formats = (
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%d.%m.%Y",
        "%d/%m/%y",
        "%d-%m-%y",
        "%d.%m.%y",
    )

    for date_format in formats:
        try:
            datetime.strptime(value, date_format)
            return "passed", "Date is valid."
        except ValueError:
            continue

    return "failed", "Date is invalid or uses an unsupported format."


def _validate_amount(value):
    normalized = str(value).strip().replace(",", "").replace("₹", "").strip()

    try:
        amount = Decimal(normalized)
    except InvalidOperation:
        return "failed", "Amount is not a valid number."

    if not amount.is_finite() or amount < 0:
        return "failed", "Amount must be a non-negative finite number."

    return "passed", "Amount format is valid."


def _validate_account_number(value):
    value = str(value).strip().replace(" ", "").replace("-", "")

    if re.fullmatch(r"[0-9Xx*]{6,24}", value):
        return "passed", "Account number structure is valid."

    return "failed", "Account number structure is invalid."


FIELD_RULES = {
    "pan_number": _validate_pan,
    "ifsc": _validate_ifsc,
    "aadhaar_last4": _validate_aadhaar_last4,
    "date": _validate_date,
    "date_of_birth": _validate_date_of_birth,
    "gross_salary": _validate_amount,
    "net_salary": _validate_amount,
    "gross_total_income": _validate_amount,
    "taxable_income": _validate_amount,
    "tds": _validate_amount,
    "bill_amount": _validate_amount,
    "account_number": _validate_account_number,
}


def _cross_field_checks(fields: dict) -> list:
    """Checks that need more than one field, or field metadata, not just a value."""
    checks = []

    # Aadhaar: Verhoeff check digit, computed on the full number before masking.
    aadhaar = fields.get("aadhaar_last4")
    if isinstance(aadhaar, dict) and aadhaar.get("checksum_valid") is not None:
        if aadhaar["checksum_valid"]:
            checks.append(_check(
                "aadhaar_checksum", "passed",
                "Aadhaar number passes the Verhoeff check digit.",
            ))
        else:
            checks.append(_check(
                "aadhaar_checksum", "failed",
                "Aadhaar number fails the Verhoeff check digit: at least one digit "
                "was misread, or the number is not a real Aadhaar number.",
            ))

    pan = str(_get_value(fields.get("pan_number")) or "").strip().upper()

    # PAN 4th character: must be a known holder (taxpayer) status.
    if re.fullmatch(r"[A-Z]{5}[0-9]{4}[A-Z]", pan):
        code = pan[3]
        if code in PAN_HOLDER_TYPES:
            checks.append(_check(
                "pan_holder_type", "passed",
                f"PAN 4th letter '{code}' means holder type: {PAN_HOLDER_TYPES[code]}.",
            ))
        else:
            checks.append(_check(
                "pan_holder_type", "failed",
                f"PAN 4th letter '{code}' is not a valid holder type, so the PAN was "
                "probably misread.",
            ))

    return checks


def verify_fields(fields: dict) -> dict:
    """
    Validate the format and basic structure of extracted OCR fields.

    This does not establish document authenticity or issuer validity.
    Missing fields are handled separately by completeness verification.
    """

    checks = []

    for field_name, validator in FIELD_RULES.items():
        if field_name not in fields:
            continue

        value = _get_value(fields[field_name])

        if value in (None, ""):
            continue

        status, message = validator(value)

        checks.append(
            _check(field_name, status, message)
        )

    checks.extend(_cross_field_checks(fields))

    failed = sum(check["status"] == "failed" for check in checks)
    passed = sum(check["status"] == "passed" for check in checks)
    warned = sum(check["status"] == "warning" for check in checks)

    if failed or warned:
        overall_status = "warning"
    elif not checks:
        overall_status = "not_performed"
    else:
        overall_status = "passed"

    return {
        "overall_status": overall_status,
        "total_checks": len(checks),
        "passed_checks": passed,
        "failed_checks": failed,
        "warning_checks": warned,
        "checks": checks,
    }
