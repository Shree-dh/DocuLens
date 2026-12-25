from app.services import application_review as ar


def _doc(doc_type, name=None, status="Needs review"):
    fields = {"name": {"value": name, "confidence": 0.9}} if name else {}
    return {"id": "d1", "document_type": doc_type, "status": status, "fields": fields}


def _with_verification(monkeypatch, status):
    monkeypatch.setattr(ar, "get_latest_verification", lambda _id: {"overall_status": status, "modules": {}})


def test_names_match_requires_full_name_and_exact_case():
    assert ar._names_match("Naveed Khan Ahmed", "Naveed  Khan Ahmed")
    assert not ar._names_match("naveed khan ahmed", "Naveed Khan Ahmed")  # case differs
    assert not ar._names_match("Naveed Khan Ahmed", "NAVEED KHAN AHMED")  # case differs
    assert not ar._names_match("Naveed Ahmed", "Naveed Khan Ahmed")  # middle name missing
    assert not ar._names_match("Ahmed Naveed", "Naveed Ahmed")  # different order
    assert not ar._names_match("Naveed Ahmed", "Rahul Sharma")


def test_verified_when_type_matches_and_verification_passed(monkeypatch):
    _with_verification(monkeypatch, "passed")
    result = ar.check_document(_doc("PAN Card", "Naveed Ahmed"), "PAN Card")
    assert result["state"] == "verified"
    assert not result["blockers"] and not result["warnings"]


def test_wrong_document_in_slot_blocks(monkeypatch):
    _with_verification(monkeypatch, "passed")
    result = ar.check_document(_doc("Aadhaar Card"), "PAN Card")
    assert result["state"] == "failed"
    assert "not 'PAN Card'" in result["blockers"][0]


def test_failed_verification_and_rejection_block(monkeypatch):
    _with_verification(monkeypatch, "failed")
    result = ar.check_document(_doc("PAN Card", status="Rejected"), "PAN Card")
    assert result["state"] == "failed"
    assert len(result["blockers"]) == 2


def _app(name="Naveed Ahmed", **details):
    return {"applicant_name": name, "applicant_details": details}


def _d(doc_type, **fields):
    return {"id": doc_type, "document_type": doc_type,
            "fields": {k: {"value": v, "confidence": 0.9} for k, v in fields.items()}}


def _by_field(results):
    return {r["field"]: r for r in results}


def test_entered_details_verified_against_documents():
    results = _by_field(ar.verify_application_details(
        _app(date_of_birth="1990-08-14", pan_number="abcpv1234k", aadhaar_last4="5678"),
        [_d("PAN Card", name="NAVEED AHMED", pan_number="ABCPV1234K", date_of_birth="14/08/1990"),
         _d("Aadhaar Card", name="Naveed Ahmed", date_of_birth="14-08-1990", aadhaar_last4="XXXX-XXXX-5678")],
    ))
    assert {k: r["status"] for k, r in results.items()} == {
        "applicant_name": "verified", "date_of_birth": "verified",
        "pan_number": "verified", "aadhaar_last4": "verified",
    }


def test_wrong_pan_on_application_blocks():
    (result,) = [r for r in ar.verify_application_details(
        _app(pan_number="ABCPV9999K"), [_d("PAN Card", pan_number="ABCPV1234K")]
    ) if r["field"] == "pan_number"]
    assert result["status"] == "mismatch" and result["blocking"]


def test_name_verified_against_aadhaar_only():
    # A different name on the PAN card or salary slip is ignored.
    results = _by_field(ar.verify_application_details(
        _app(), [_d("Aadhaar Card", name="Naveed Ahmed"), _d("PAN Card", name="RAHUL SHARMA"),
                 _d("Salary Slip", name="NAVEEO AHMEO")]))
    assert results["applicant_name"]["status"] == "verified"
    assert [o["document_type"] for o in results["applicant_name"]["observations"]] == ["Aadhaar Card"]

    mismatch = _by_field(ar.verify_application_details(_app(), [_d("Aadhaar Card", name="RAHUL SHARMA")]))
    assert mismatch["applicant_name"]["status"] == "mismatch" and mismatch["applicant_name"]["blocking"]

    no_aadhaar = _by_field(ar.verify_application_details(_app(), [_d("PAN Card", name="NAVEED AHMED")]))
    assert no_aadhaar["applicant_name"]["status"] == "no_source"


def test_masked_account_and_salary_tolerance():
    results = _by_field(ar.verify_application_details(
        _app(account_number="001234567890", net_salary="50000"),
        [_d("Bank Statement", account_number="XXXXXXXX7890"), _d("Salary Slip", net_salary="51,200")],
    ))
    assert results["account_number"]["status"] == "verified"
    assert results["net_salary"]["status"] == "verified"


def test_detail_without_a_source_document_or_unreadable():
    results = _by_field(ar.verify_application_details(
        _app(ifsc="HDFC0001234", employer_name="Acme"), [_d("Salary Slip")]))
    assert results["ifsc"]["status"] == "no_source"
    assert results["employer_name"]["status"] == "not_found"
    assert not any(r["blocking"] for r in results.values())
