
from datetime import datetime, timezone
from types import SimpleNamespace

import fitz
import pytest

from app.services.verification import digital_signature


def create_test_pdf():
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "ExtractIQ Digital Signature Test")
    content = doc.tobytes()
    doc.close()
    return content


def fake_signature_status(
    intact=True,
    valid=True,
    trusted=False,
    revoked=False,
    docmdp_ok=True,
    modification_level="NONE",
    coverage="ENTIRE_FILE",
):
    return SimpleNamespace(
        intact=intact,
        valid=valid,
        trusted=trusted,
        revoked=revoked,
        docmdp_ok=docmdp_ok,
        modification_level=modification_level,
        coverage=coverage,
        signer_reported_dt=datetime.now(timezone.utc),
    )


def fake_embedded_signature():
    return SimpleNamespace(
        field_name="Signature1",
        signer_cert=None,
    )


def mock_pdf_reader(monkeypatch, signatures):
    monkeypatch.setattr(
        digital_signature,
        "PdfFileReader",
        lambda stream: SimpleNamespace(
            embedded_signatures=signatures
        ),
    )


def test_non_pdf_document():
    result = digital_signature.verify_digital_signatures(
        b"test content",
        "document.txt",
    )

    assert result["overall_status"] == "not_applicable"
    assert result["signatures_found"] == 0


def test_empty_file():
    result = digital_signature.verify_digital_signatures(
        b"",
        "empty.pdf",
    )

    assert result["overall_status"] == "error"
    assert result["signatures_found"] == 0


def test_unsigned_pdf(monkeypatch):
    mock_pdf_reader(monkeypatch, [])

    result = digital_signature.verify_digital_signatures(
        create_test_pdf(),
        "unsigned.pdf",
    )

    assert result["overall_status"] == "not_detected"
    assert result["signatures_found"] == 0


def test_valid_digital_signature(monkeypatch):
    mock_pdf_reader(
        monkeypatch,
        [fake_embedded_signature()],
    )

    monkeypatch.setattr(
        digital_signature,
        "validate_pdf_signature",
        lambda signature: fake_signature_status(),
    )

    result = digital_signature.verify_digital_signatures(
        create_test_pdf(),
        "signed.pdf",
    )

    assert result["signatures_found"] == 1

    signature = result["signatures"][0]

    assert signature["cryptographic_validity"] == "valid"
    assert signature["document_integrity"] == "valid"
    assert signature["certificate_trust"] == "not_checked"
    assert signature["revocation_status"] == "not_checked"


def test_modified_signed_pdf(monkeypatch):
    mock_pdf_reader(
        monkeypatch,
        [fake_embedded_signature()],
    )

    monkeypatch.setattr(
        digital_signature,
        "validate_pdf_signature",
        lambda signature: fake_signature_status(
            docmdp_ok=False,
            modification_level="OTHER",
            coverage="ENTIRE_REVISION",
        ),
    )

    result = digital_signature.verify_digital_signatures(
        create_test_pdf(),
        "modified_signed.pdf",
    )

    signature = result["signatures"][0]

    assert signature["cryptographic_validity"] == "valid"
    assert signature["document_integrity"] == "valid"
    assert signature["modification_policy"] == "non_compliant"
    assert signature["modification_level"] == "OTHER"
    assert result["overall_status"] == "warning"


def test_invalid_digital_signature(monkeypatch):
    mock_pdf_reader(
        monkeypatch,
        [fake_embedded_signature()],
    )

    monkeypatch.setattr(
        digital_signature,
        "validate_pdf_signature",
        lambda signature: fake_signature_status(
            intact=False,
            valid=False,
        ),
    )

    result = digital_signature.verify_digital_signatures(
        create_test_pdf(),
        "invalid_signed.pdf",
    )

    signature = result["signatures"][0]

    assert signature["cryptographic_validity"] == "invalid"
    assert signature["document_integrity"] == "invalid"
    assert result["overall_status"] == "warning"


def test_signature_validation_exception(monkeypatch):
    mock_pdf_reader(
        monkeypatch,
        [fake_embedded_signature()],
    )

    def raise_validation_error(signature):
        raise ValueError("Test validation failure")

    monkeypatch.setattr(
        digital_signature,
        "validate_pdf_signature",
        raise_validation_error,
    )

    result = digital_signature.verify_digital_signatures(
        create_test_pdf(),
        "error_signed.pdf",
    )

    assert result["overall_status"] == "warning"
    assert result["signatures_found"] == 1
    assert result["signatures"][0]["cryptographic_validity"] == "error"


def test_malformed_pdf():
    result = digital_signature.verify_digital_signatures(
        b"This is not a valid PDF",
        "malformed.pdf",
    )

    assert result["overall_status"] == "error"
    assert result["signatures_found"] == 0
