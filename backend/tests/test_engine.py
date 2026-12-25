
import pytest

from app.services.verification import engine


def fake_integrity(status="passed"):
    return {
        "overall_status": status,
        "filename": "test.pdf",
        "file_type": "pdf",
        "checks": [],
    }


def fake_quality(status="passed"):
    return {
        "overall_status": status,
        "checks": [],
    }


def fake_tampering(status="passed"):
    return {
        "overall_status": status,
        "checks": [],
    }


def fake_qr_verification(status="not_detected"):
    return {
        "overall_status": status,
        "qr_codes_found": 0,
        "pages_scanned": 1,
        "issuer_verified": False,
        "checks": [],
        "codes": [],
    }


@pytest.fixture(autouse=True)
def mock_digital_signature_verification(monkeypatch):
    monkeypatch.setattr(
        engine,
        "verify_digital_signatures",
        lambda content, filename: {
            "overall_status": "not_detected",
            "signatures_found": 0,
            "checks": [],
            "signatures": [],
        },
    )


def test_preflight_stops_when_integrity_fails(monkeypatch):
    monkeypatch.setattr(
        engine,
        "verify_file_integrity",
        lambda content, filename: fake_integrity("failed"),
    )

    def quality_should_not_run(content, filename):
        pytest.fail("Quality check should not run")

    monkeypatch.setattr(
        engine,
        "verify_document_quality",
        quality_should_not_run,
    )

    monkeypatch.setattr(
        engine,
        "verify_document_tampering",
        lambda content, filename: fake_tampering(),
    )

    result = engine.run_preflight(b"test", "test.pdf")

    assert result["overall_status"] == "failed"
    assert result["recommendation"] == "request_reupload"
    assert result["modules"]["document_quality"]["overall_status"] == "not_performed"


def test_preflight_passes_when_all_checks_pass(monkeypatch):
    monkeypatch.setattr(
        engine,
        "verify_file_integrity",
        lambda content, filename: fake_integrity("passed"),
    )

    monkeypatch.setattr(
        engine,
        "verify_document_quality",
        lambda content, filename: fake_quality("passed"),
    )

    monkeypatch.setattr(
        engine,
        "verify_document_tampering",
        lambda content, filename: fake_tampering(),
    )

    monkeypatch.setattr(
        engine,
        "verify_qr_codes",
        lambda content, filename: fake_qr_verification(),
    )

    result = engine.run_preflight(b"test", "test.pdf")

    assert result["overall_status"] == "passed"
    assert result["recommendation"] == "proceed_to_review"


def test_preflight_returns_warning_for_quality_warning(monkeypatch):
    monkeypatch.setattr(
        engine,
        "verify_file_integrity",
        lambda content, filename: fake_integrity("passed"),
    )

    monkeypatch.setattr(
        engine,
        "verify_document_quality",
        lambda content, filename: fake_quality("warning"),
    )

    monkeypatch.setattr(
        engine,
        "verify_document_tampering",
        lambda content, filename: fake_tampering(),
    )

    result = engine.run_preflight(b"test", "test.pdf")

    assert result["overall_status"] == "warning"
    assert result["recommendation"] == "manual_review"
def test_verification_stops_when_integrity_failed():
    preflight = {
        "engine": engine.ENGINE_NAME,
        "engine_version": engine.ENGINE_VERSION,
        "overall_status": "failed",
        "recommendation": "request_reupload",
        "modules": {
            "file_integrity": fake_integrity("failed"),
            "document_quality": {
                "overall_status": "not_performed",
                "checks": [],
            },
            "completeness": {
                "overall_status": "not_performed",
                "checks": [],
            },
        },
    }

    result = engine.run_verification(
        b"test",
        "test.pdf",
        preflight=preflight,
    )

    assert result["overall_status"] == "failed"


def test_verification_passes_with_complete_fields(monkeypatch):
    monkeypatch.setattr(
        engine,
        "verify_file_integrity",
        lambda content, filename: fake_integrity("passed"),
    )

    monkeypatch.setattr(
        engine,
        "verify_qr_codes",
        lambda content, filename: fake_qr_verification(),
    )

    monkeypatch.setattr(
        engine,
        "verify_document_quality",
        lambda content, filename: fake_quality("passed"),
    )

    monkeypatch.setattr(
        engine,
        "verify_document_tampering",
        lambda content, filename: fake_tampering(),
    )

    fields = {
        "name": {"value": "Test User", "confidence": 0.95},
        "pan_number": {"value": "ABCPU1234F", "confidence": 0.95},
    }

    result = engine.run_verification(
        b"test",
        "test.pdf",
        "PAN Card",
        fields,
    )

    assert result["overall_status"] == "passed"


def test_verification_without_completeness_fields(monkeypatch):
    monkeypatch.setattr(
        engine,
        "verify_file_integrity",
        lambda content, filename: fake_integrity("passed"),
    )

    monkeypatch.setattr(
        engine,
        "verify_qr_codes",
        lambda content, filename: fake_qr_verification(),
    )

    monkeypatch.setattr(
        engine,
        "verify_document_quality",
        lambda content, filename: fake_quality("passed"),
    )

    monkeypatch.setattr(
        engine,
        "verify_document_tampering",
        lambda content, filename: fake_tampering(),
    )

    result = engine.run_verification(
        b"test",
        "test.pdf",
    )

    assert result["overall_status"] == "passed"


def test_preflight_results_are_reused(monkeypatch):
    def should_not_run(*args, **kwargs):
        pytest.fail("Preflight checks should not run again")

    monkeypatch.setattr(
        engine,
        "verify_file_integrity",
        should_not_run,
    )

    monkeypatch.setattr(
        engine,
        "verify_document_quality",
        should_not_run,
    )

    monkeypatch.setattr(
        engine,
        "verify_document_tampering",
        should_not_run,
    )

    preflight = {
        "engine": engine.ENGINE_NAME,
        "engine_version": engine.ENGINE_VERSION,
        "overall_status": "passed",
        "recommendation": "proceed_to_review",
        "modules": {
            "file_integrity": fake_integrity("passed"),
            "document_quality": fake_quality("passed"),
            "completeness": {
                "overall_status": "not_performed",
                "checks": [],
            },
        },
    }

    fields = {
        "name": {"value": "Test User", "confidence": 0.95},
        "pan_number": {"value": "ABCPU1234F", "confidence": 0.95},
    }

    result = engine.run_verification(
        b"test",
        "test.pdf",
        "PAN Card",
        fields,
        preflight,
    )

    assert result["overall_status"] == "passed"


def test_unknown_document_type_does_not_trigger_warning(monkeypatch):
    monkeypatch.setattr(
        engine,
        "verify_file_integrity",
        lambda content, filename: fake_integrity("passed"),
    )

    monkeypatch.setattr(
        engine,
        "verify_qr_codes",
        lambda content, filename: fake_qr_verification(),
    )

    monkeypatch.setattr(
        engine,
        "verify_document_quality",
        lambda content, filename: fake_quality("passed"),
    )

    monkeypatch.setattr(
        engine,
        "verify_document_tampering",
        lambda content, filename: fake_tampering(),
    )

    result = engine.run_verification(
        b"test",
        "test.pdf",
        "General Document",
        {},
    )

    assert result["modules"]["completeness"]["overall_status"] == "not_applicable"
    assert result["overall_status"] == "passed"



def test_preflight_returns_warning_for_digital_signature_warning(monkeypatch):
    monkeypatch.setattr(
        engine,
        "verify_file_integrity",
        lambda content, filename: fake_integrity("passed"),
    )

    monkeypatch.setattr(
        engine,
        "verify_document_quality",
        lambda content, filename: fake_quality("passed"),
    )

    monkeypatch.setattr(
        engine,
        "verify_document_tampering",
        lambda content, filename: fake_tampering("passed"),
    )

    monkeypatch.setattr(
        engine,
        "verify_qr_codes",
        lambda content, filename: fake_qr_verification(),
    )

    monkeypatch.setattr(
        engine,
        "verify_digital_signatures",
        lambda content, filename: {
            "overall_status": "warning",
            "signatures_found": 1,
            "checks": [],
            "signatures": [],
        },
    )

    result = engine.run_preflight(b"test", "test.pdf")

    assert result["modules"]["digital_signature"]["overall_status"] == "warning"
    assert result["overall_status"] == "warning"
    assert result["recommendation"] == "manual_review"