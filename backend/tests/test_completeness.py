import pytest

from app.services.verification.completeness import verify_completeness


def make_fields(field_names, confidence=0.90):
    return {
        name: {
            "value": f"TEST_{name}",
            "confidence": confidence,
            "source": "test",
            "masked": False,
        }
        for name in field_names
    }


def test_pan_card_complete():
    fields = make_fields(["name", "pan_number"])

    result = verify_completeness("PAN Card", fields)

    assert result["overall_status"] == "passed"
    assert result["completeness_score"] == 100.0
    assert result["missing_fields"] == []


def test_pan_card_missing_field():
    fields = make_fields(["name"])

    result = verify_completeness("PAN Card", fields)

    assert result["overall_status"] == "incomplete"
    assert result["missing_fields"] == ["pan_number"]
    assert result["completeness_score"] == 50.0


def test_low_confidence_field():
    fields = make_fields(["name", "pan_number"])
    fields["pan_number"]["confidence"] = 0.40

    result = verify_completeness("PAN Card", fields)

    assert result["overall_status"] == "warning"
    assert result["uncertain_fields"] == ["pan_number"]
    assert result["completeness_score"] == 100.0

def test_empty_field_is_missing():
    fields = make_fields(["name", "pan_number"])
    fields["pan_number"]["value"] = ""

    result = verify_completeness("PAN Card", fields)

    assert result["overall_status"] == "incomplete"
    assert "pan_number" in result["missing_fields"]


def test_unknown_document_type():
    result = verify_completeness("General Document", {})

    assert result["overall_status"] == "not_applicable"
    assert result["completeness_score"] is None
    assert result["required_fields"] == []


def test_salary_slip_complete():
    fields = make_fields([
        "name",
        "gross_salary",
        "net_salary",
    ])

    result = verify_completeness("Salary Slip", fields)

    assert result["overall_status"] == "passed"
    assert result["completeness_score"] == 100.0


def test_multiple_missing_fields():
    fields = make_fields(["pan_number"])

    result = verify_completeness("ITR", fields)

    assert result["overall_status"] == "incomplete"
    assert len(result["missing_fields"]) == 3
    assert result["completeness_score"] == 25.0


@pytest.mark.parametrize(
    "doc_type",
    [
        "Aadhaar Card",
        "PAN Card",
        "Salary Slip",
        "Bank Statement",
        "Form 16",
        "ITR",
        "Electricity Bill",
    ],
)
def test_required_fields_exist_for_supported_documents(doc_type):
    from app.services.verification.completeness import REQUIRED_FIELDS

    result = verify_completeness(
        doc_type,
        make_fields(REQUIRED_FIELDS[doc_type]),
    )

    assert result["overall_status"] == "passed"
    assert result["completeness_score"] == 100.0