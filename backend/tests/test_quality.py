import io
import fitz
import numpy as np

from PIL import Image, ImageDraw, ImageFilter

from app.services.verification.quality import verify_document_quality


def create_image(size=(1200, 1600), background=255):
    image = Image.new("RGB", size, (background, background, background))
    draw = ImageDraw.Draw(image)

    draw.text((100, 100), "EXTRACTIQ TEST DOCUMENT", fill=(0, 0, 0))
    draw.text((100, 200), "Name: RAHUL KUMAR", fill=(0, 0, 0))
    draw.text((100, 300), "Document Verification Test", fill=(0, 0, 0))
    draw.line((100, 400, 1000, 400), fill=(0, 0, 0), width=4)

    return image


def image_to_bytes(image):
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def create_pdf(page_count=2):
    document = fitz.open()

    for number in range(page_count):
        page = document.new_page()
        page.insert_text(
            (72, 72),
            f"ExtractIQ Test Document - Page {number + 1}"
        )

    content = document.tobytes()
    document.close()

    return content


def get_check(result, check_name):
    return next(
        check
        for check in result["pages"][0]["checks"]
        if check["name"] == check_name
    )


def test_clear_document_quality_analysis():
    result = verify_document_quality(
        image_to_bytes(create_image()),
        "sample.png"
    )

    assert result["overall_status"] in {"passed", "warning"}
    assert result["pages_analyzed"] == 1
    assert result["total_checks"] == 6


def test_blurred_document_detection():
    image = create_image().filter(
        ImageFilter.GaussianBlur(radius=8)
    )

    result = verify_document_quality(
        image_to_bytes(image),
        "blurred.png"
    )

    assert get_check(result, "blur")["status"] == "warning"


def test_low_resolution_detection():
    image = create_image(size=(200, 200))

    result = verify_document_quality(
        image_to_bytes(image),
        "low_resolution.png"
    )

    assert get_check(result, "resolution")["status"] == "warning"


def test_dark_document_detection():
    image = create_image(background=20)

    result = verify_document_quality(
        image_to_bytes(image),
        "dark.png"
    )

    assert get_check(result, "brightness")["status"] == "warning"


def test_low_contrast_detection():
    image = Image.new("RGB", (1200, 1600), (180, 180, 180))
    draw = ImageDraw.Draw(image)
    draw.text((100, 100), "LOW CONTRAST DOCUMENT", fill=(170, 170, 170))

    result = verify_document_quality(
        image_to_bytes(image),
        "low_contrast.png"
    )

    assert get_check(result, "contrast")["status"] == "warning"


def test_skew_check_is_reported():
    image = create_image().rotate(
        10,
        expand=True,
        fillcolor="white"
    )

    result = verify_document_quality(
        image_to_bytes(image),
        "skewed.png"
    )

    skew = get_check(result, "skew")

    assert skew["status"] in {"passed", "warning"}
    assert "estimated_angle_degrees" in skew["details"]


def test_noise_check_is_reported():
    image = create_image()
    pixels = np.array(image).astype(np.int16)

    rng = np.random.default_rng(42)
    noise = rng.normal(0, 50, pixels.shape)

    noisy_pixels = np.clip(
        pixels + noise, 0, 255
    ).astype(np.uint8)

    noisy_image = Image.fromarray(noisy_pixels)

    result = verify_document_quality(
        image_to_bytes(noisy_image),
        "noisy.png"
    )

    noise_check = get_check(result, "noise")

    assert noise_check["status"] in {"passed", "warning"}
    assert "noise_score" in noise_check["details"]


def test_invalid_image_returns_error():
    result = verify_document_quality(
        b"invalid image content",
        "invalid.png"
    )

    assert result["overall_status"] == "error"
    assert result["quality_score"] == 0


def test_multi_page_pdf():
    result = verify_document_quality(
        create_pdf(page_count=2),
        "multi_page.pdf"
    )

    assert result["pages_analyzed"] == 2
    assert result["total_checks"] == 12
    assert len(result["pages"]) == 2
