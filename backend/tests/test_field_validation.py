
import pytest

from app.services.verification.field_validation import verify_fields


def test_valid_pan():
    result = verify_fields({
        "pan_number": {"value": "ABCPE1234F"}
    })
    assert result["overall_status"] == "passed"


def test_invalid_pan():
    result = verify_fields({
        "pan_number": {"value": "ABC123"}
    })
    assert result["overall_status"] == "warning"
    assert result["failed_checks"] == 1


def test_valid_ifsc():
    result = verify_fields({
        "ifsc": {"value": "HDFC0001234"}
    })
    assert result["overall_status"] == "passed"


def test_invalid_ifsc():
    result = verify_fields({
        "ifsc": {"value": "INVALID"}
    })
    assert result["overall_status"] == "warning"


def test_valid_masked_aadhaar():
    result = verify_fields({
        "aadhaar_last4": {"value": "XXXX-XXXX-1234"}
    })
    assert result["overall_status"] == "passed"


def test_invalid_masked_aadhaar():
    result = verify_fields({
        "aadhaar_last4": {"value": "123456789012"}
    })
    assert result["overall_status"] == "warning"


def test_valid_date():
    result = verify_fields({
        "date_of_birth": {"value": "05/07/2001"}
    })
    assert result["overall_status"] == "passed"


def test_invalid_date():
    result = verify_fields({
        "date_of_birth": {"value": "31/02/2025"}
    })
    assert result["overall_status"] == "warning"


@pytest.mark.parametrize(
    "amount",
    ["50,000.00", "50000", "₹50,000.00"],
)
def test_valid_amount(amount):
    result = verify_fields({
        "gross_salary": {"value": amount}
    })
    assert result["overall_status"] == "passed"


@pytest.mark.parametrize(
    "amount",
    ["abc", "-500", "NaN", "Infinity"],
)
def test_invalid_amount(amount):
    result = verify_fields({
        "gross_salary": {"value": amount}
    })
    assert result["overall_status"] == "warning"


def test_valid_account_number():
    result = verify_fields({
        "account_number": {"value": "123456789012"}
    })
    assert result["overall_status"] == "passed"


def test_invalid_account_number():
    result = verify_fields({
        "account_number": {"value": "123"}
    })
    assert result["overall_status"] == "warning"


def test_empty_fields_not_performed():
    result = verify_fields({})
    assert result["overall_status"] == "not_performed"
