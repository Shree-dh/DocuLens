import io
import fitz
from PIL import Image

from app.services.verification import file_integrity
from app.services.verification.file_integrity import verify_file_integrity


def create_png():
    buffer = io.BytesIO()
    image = Image.new("RGB", (100, 100), "white")
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def create_pdf():
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "ExtractIQ Test Document")
    content = document.tobytes()
    document.close()
    return content


def test_valid_png():
    result = verify_file_integrity(create_png(), "sample.png")

    assert result["overall_status"] == "passed"
    assert result["file_type"] == "png"


def test_valid_pdf():
    result = verify_file_integrity(create_pdf(), "sample.pdf")

    assert result["overall_status"] == "passed"
    assert result["file_type"] == "pdf"
    assert result["page_count"] == 1


def test_empty_file_rejected():
    result = verify_file_integrity(b"", "empty.pdf")

    assert result["overall_status"] == "failed"

def test_unsupported_extension():
    result = verify_file_integrity(b"sample data", "sample.exe")

    assert result["overall_status"] == "failed"


def test_invalid_file_signature():
    result = verify_file_integrity(b"invalid content", "sample.png")

    assert result["overall_status"] == "failed"


def test_extension_signature_mismatch():
    result = verify_file_integrity(create_png(), "sample.pdf")

    assert result["overall_status"] == "failed"


def test_corrupted_pdf():
    result = verify_file_integrity(
        b"%PDF-1.7\ninvalid pdf content",
        "corrupted.pdf"
    )

    assert result["overall_status"] == "failed"


def test_file_size_limit(monkeypatch):
    monkeypatch.setattr(file_integrity, "MAX_UPLOAD_MB", 0)

    result = verify_file_integrity(create_png(), "large.png")

    assert result["overall_status"] == "failed"