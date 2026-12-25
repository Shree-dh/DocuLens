from app.services.verification import engine


def passing_preflight():
    return {
        "engine": engine.ENGINE_NAME,
        "engine_version": engine.ENGINE_VERSION,
        "overall_status": "passed",
        "recommendation": "proceed_to_review",
        "modules": {
            "file_integrity": {"overall_status": "passed", "checks": []},
            "document_quality": {"overall_status": "passed", "checks": []},
            "completeness": {"overall_status": "not_performed", "checks": []},
            "field_validation": {"overall_status": "not_performed", "checks": []},
        },
    }


def test_valid_pan_passes_field_validation(monkeypatch):
    monkeypatch.setattr(
        engine,
        "verify_completeness",
        lambda doc_type, fields: {
            "overall_status": "passed",
            "checks": [],
        },
    )

    result = engine.run_verification(
        b"document",
        "pan.pdf",
        "PAN",
        {"pan_number": {"value": "ABCPE1234F"}},
        preflight=passing_preflight(),
    )

    assert result["modules"]["field_validation"]["overall_status"] == "passed"
    assert result["overall_status"] == "passed"


def test_invalid_pan_triggers_manual_review(monkeypatch):
    monkeypatch.setattr(
        engine,
        "verify_completeness",
        lambda doc_type, fields: {
            "overall_status": "passed",
            "checks": [],
        },
    )

    result = engine.run_verification(
        b"document",
        "pan.pdf",
        "PAN",
        {"pan_number": {"value": "INVALID"}},
        preflight=passing_preflight(),
    )

    assert result["modules"]["field_validation"]["overall_status"] == "warning"
    assert result["overall_status"] == "warning"
    assert result["recommendation"] == "manual_review"


def test_missing_fields_skip_field_validation():
    result = engine.run_verification(
        b"document",
        "document.pdf",
        preflight=passing_preflight(),
    )

    assert result["modules"]["field_validation"]["overall_status"] == "not_performed"


def test_integrity_failure_skips_field_validation():
    preflight = passing_preflight()
    preflight["modules"]["file_integrity"]["overall_status"] = "failed"

    result = engine.run_verification(
        b"document",
        "document.pdf",
        fields={"pan_number": {"value": "ABCDE1234F"}},
        preflight=preflight,
    )

    assert result["modules"]["field_validation"]["overall_status"] == "not_performed"
    assert result["overall_status"] == "passed"
