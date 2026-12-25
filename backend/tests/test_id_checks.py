from datetime import date

import pytest

from app.services.extractors import extract
from app.services.id_checks import (
    aadhaar_valid,
    pan_holder_type,
    verhoeff_valid,
)
from app.services.locate import locate_fields
from app.services.verification.field_validation import (
    _validate_date_of_birth,
    verify_fields,
)


def _check(result, name):
    return next(c for c in result["checks"] if c["name"] == name)


# --- Verhoeff / Aadhaar ------------------------------------------------------

def test_verhoeff_known_vectors():
    # Standard Verhoeff example: the check digit for 236 is 3.
    assert verhoeff_valid("2363")
    assert not verhoeff_valid("2364")


def test_aadhaar_valid_and_single_digit_misread():
    assert aadhaar_valid("2345 6789 0124")
    assert not aadhaar_valid("2345 6789 0125")


def test_aadhaar_cannot_start_with_0_or_1():
    # Aadhaar numbers never start with 0 or 1, whatever the check digit says.
    assert not aadhaar_valid("0345 6789 0124")
    assert not aadhaar_valid("1345 6789 0124")


def test_extractor_prefers_checksum_valid_number_and_never_stores_it():
    # The misread number comes first; the checksum-valid one must win.
    text = "GOVERNMENT OF INDIA\nRef 9876 5432 1098\n2345 6789 0124"
    fields = extract(text, "Aadhaar Card")
    assert fields["aadhaar_last4"]["value"] == "XXXX-XXXX-0124"
    assert fields["aadhaar_last4"]["checksum_valid"] is True
    assert "234567890124" not in str(fields)


def test_aadhaar_checksum_failure_is_reported():
    fields = extract("GOVERNMENT OF INDIA\n2345 6789 0125", "Aadhaar Card")
    assert fields["aadhaar_last4"]["checksum_valid"] is False
    result = verify_fields(fields)
    assert _check(result, "aadhaar_checksum")["status"] == "failed"
    assert result["overall_status"] == "warning"


def test_old_aadhaar_records_without_checksum_are_not_penalised():
    result = verify_fields({"aadhaar_last4": {"value": "XXXX-XXXX-1234"}})
    assert all(c["name"] != "aadhaar_checksum" for c in result["checks"])
    assert result["overall_status"] == "passed"


# --- PAN 4th character: holder type -----------------------------------------

@pytest.mark.parametrize("pan,code,label", [
    ("ABCPE1234F", "P", "Individual"),
    ("ABCCE1234F", "C", "Company"),
    ("ABCHE1234F", "H", "Hindu Undivided Family (HUF)"),
    ("ABCFE1234F", "F", "Firm / LLP"),
    ("ABCTE1234F", "T", "Trust"),
])
def test_pan_holder_type(pan, code, label):
    assert pan_holder_type(pan) == (code, label)


def test_invalid_holder_letter_fails_validation():
    assert pan_holder_type("ABCDE1234F") is None
    result = verify_fields({"pan_number": {"value": "ABCDE1234F"}})
    assert _check(result, "pan_holder_type")["status"] == "failed"


def test_extractor_adds_holder_type_field():
    fields = extract("Permanent Account Number\nBKLPV5678Q\nName: RAHUL VERMA", "PAN Card")
    assert fields["pan_holder_type"]["value"] == "Individual"
    assert fields["pan_holder_type"]["code"] == "P"


# --- Date of birth -----------------------------------------------------------

TODAY = date(2026, 11, 30)


@pytest.mark.parametrize("dob,status", [
    ("14/03/1991", "passed"),
    ("01/01/2030", "failed"),   # future
    ("14/03/2012", "warning"),  # under 18
    ("01/01/1910", "warning"),  # over 100
    ("31/02/1990", "failed"),   # not a date
])
def test_date_of_birth(dob, status):
    assert _validate_date_of_birth(dob, today=TODAY)[0] == status


def test_eighteenth_birthday_boundary():
    assert _validate_date_of_birth("30/11/2008", today=TODAY)[0] == "passed"
    assert _validate_date_of_birth("01/12/2008", today=TODAY)[0] == "warning"


# --- Field locations ---------------------------------------------------------

PAGES = [{
    "page": 1,
    "lines": [
        {"text": "INCOME TAX DEPARTMENT", "box": [0.1, 0.05, 0.6, 0.08]},
        {"text": "BKLPV5678Q", "box": [0.1, 0.40, 0.3, 0.45]},
        {"text": "Name:", "box": [0.1, 0.50, 0.18, 0.55]},
        {"text": "RAHUL VERMA", "box": [0.2, 0.50, 0.45, 0.55]},
        {"text": "2345 6789 0124", "box": [0.1, 0.70, 0.4, 0.75]},
    ],
}]


def test_locate_fields_finds_values_and_shares_pan_location():
    fields = {
        "pan_number": {"value": "BKLPV5678Q"},
        "pan_holder_type": {"value": "Individual"},
        "name": {"value": "RAHUL VERMA"},
        "aadhaar_last4": {"value": "XXXX-XXXX-0124"},
        "transaction_rows": {"value": [{"date": "x"}]},
        "missing": {"value": "NOT ON PAGE"},
    }
    locate_fields(fields, PAGES)
    assert fields["pan_number"]["location"] == {"page": 1, "box": [0.1, 0.40, 0.3, 0.45]}
    assert fields["pan_holder_type"]["location"] == fields["pan_number"]["location"]
    # Tightest match wins: the value's own box, not "Name:" + value.
    assert fields["name"]["location"]["box"] == [0.2, 0.50, 0.45, 0.55]
    assert fields["aadhaar_last4"]["location"]["box"] == [0.1, 0.70, 0.4, 0.75]
    assert "location" not in fields["transaction_rows"]
    assert "location" not in fields["missing"]


def test_locate_value_split_across_two_boxes():
    pages = [{"page": 2, "lines": [
        {"text": "PRIYA", "box": [0.1, 0.2, 0.2, 0.25]},
        {"text": "NAIR", "box": [0.22, 0.2, 0.3, 0.25]},
    ]}]
    fields = {"name": {"value": "PRIYA NAIR"}}
    locate_fields(fields, pages)
    assert fields["name"]["location"] == {"page": 2, "box": [0.1, 0.2, 0.3, 0.25]}
