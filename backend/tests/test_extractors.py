from app.services.classifier import classify
from app.services.extractors import extract


def test_form16_classification():
    assert classify(
        "FORM 16 Certificate under section 203"
    )[0] == "Form 16"


def test_pan_extraction():
    result = extract(
        "Permanent Account Number ABCDE1234F",
        "PAN Card"
    )
    assert result["pan_number"]["value"] == "ABCDE1234F"


def test_aadhaar_masked():
    result = extract(
        "Aadhaar number 1234 5678 9012",
        "Aadhaar Card"
    )
    assert result["aadhaar_last4"]["value"] == "XXXX-XXXX-9012"
    assert "aadhaar_number" not in result


def test_itr_classification_and_extraction():
    sample = """
    INCOME TAX RETURN
    PAN: ABCDE1234F
    Name: RAHUL KUMAR
    Assessment Year: 2026-27
    Gross Total Income: 950000.00
    Total Taxable Income: 800000.00
    Total TDS: 25000.00
    """

    doc_type, confidence = classify(sample, "itr_sample.pdf")
    result = extract(sample, doc_type)

    assert doc_type == "ITR"
    assert result["pan_number"]["value"] == "ABCDE1234F"
    assert result["assessment_year"]["value"] == "2026-27"
    assert result["gross_total_income"]["value"] == "950000.00"
    assert result["taxable_income"]["value"] == "800000.00"
    assert result["tds"]["value"] == "25000.00"


def test_salary_slip_extraction():
    sample = """
    SALARY SLIP
    Employee Name: RAHUL KUMAR
    Gross Salary: 45000.00
    Net Salary: 38000.00
    """

    doc_type, _ = classify(sample, "salary_slip.pdf")
    result = extract(sample, doc_type)

    assert doc_type == "Salary Slip"
    assert result["name"]["value"] == "RAHUL KUMAR"
    assert result["gross_salary"]["value"] == "45000.00"
    assert result["net_salary"]["value"] == "38000.00"


def test_bank_statement_extraction():
    sample = """
    BANK STATEMENT
    HDFC BANK
    Account Number: 123456789012
    01-Nov-2026 UPI PAYMENT 500.00 0.00
    02-Nov-2026 SALARY CREDIT 0.00 45000.00
    """

    doc_type, _ = classify(sample, "bank_statement.pdf")
    result = extract(sample, doc_type)

    assert doc_type == "Bank Statement"
    assert result["account_number"]["value"] == "123456789012"
    assert result["bank_name"]["value"] == "HDFC BANK"
    assert len(result["transaction_rows"]["value"]) == 2


def test_electricity_bill_extraction():
    sample = """
    ELECTRICITY BILL
    Consumer Number: 123456789012
    Name: RAHUL KUMAR
    PIN Code: 400001
    Total Amount Payable: 2450.00
    """

    doc_type, _ = classify(sample, "electricity_bill.pdf")
    result = extract(sample, doc_type)

    assert doc_type == "Electricity Bill"
    assert result["consumer_number"]["value"] == "123456789012"
    assert result["bill_amount"]["value"] == "2450.00"
    assert result["pin_code"]["value"] == "400001"


def test_pin_code_does_not_match_income():
    sample = """
    INCOME TAX RETURN
    Gross Total Income: 950000.00
    """

    result = extract(sample, "ITR")

    assert "pin_code" not in result


def test_pin_code_label_extraction():
    sample = "Address: Mumbai Maharashtra\nPIN Code: 400001"

    result = extract(sample, "General Document")

    assert result["pin_code"]["value"] == "400001"

def test_pan_does_not_guess_unlabelled_father_name():
    text = """
    INCOME TAX DEPARTMENT
    GOVERNMENT OF INDIA
    SAMPLE NAME
    SAMPLE FATHER
    01/01/1990
    ABCDE1234F
    """

    fields = extract(text, "PAN Card")

    assert fields["name"]["value"] == "SAMPLE NAME"
    assert "father_name" not in fields


def test_pan_extracts_explicitly_labelled_father_name():
    text = """
    INCOME TAX DEPARTMENT
    GOVERNMENT OF INDIA
    Name: SAMPLE NAME
    Father's Name: SAMPLE FATHER
    DOB: 01/01/1990
    PAN: ABCDE1234F
    """

    fields = extract(text, "PAN Card")

    assert fields["name"]["value"] == "SAMPLE NAME"
    assert fields["father_name"]["value"] == "SAMPLE FATHER"



def test_pan_real_ocr_regression_samples():
    samples = {
        "Sample 2": {
            "text": """
            FRI
            TRaR
            INCOMETAXDEPARTMENT
            GOVT.OFINDIA
            RAHULGUPTA
            SURESH GUPTA
            23/11/1974
            Permanent Account Namber
            ABCDE1234F
            SAMPLE-IMMIHELP.COM
            """,
            "name": "SURESH GUPTA",
            "pan_number": "ABCDE1234F",
            "date_of_birth": "23/11/1974",
        },
        "Sample 3": {
            "text": """
            E
            ParAPT
            INCOMETAXDEPARTMENT
            GOVERNMENTOFINDIA
            SAMPLE NAME
            SAMPLE FATHER
            01/01/1990
            ABCDE1234F
            Signatire
            """,
            "name": "SAMPLE NAME",
            "pan_number": "ABCDE1234F",
            "date_of_birth": "01/01/1990",
        },
        "Sample 4": {
            "text": """
            BIRRRY
            TRO
            INCOMETAX DEPARTMENT
            GOVT.OFINDIA
            BARACK OBAMA
            BARACK OBAMA Sr.
            Permanent Account Number
            ANYPAN4YOU
            Sample Pan
            http://www.taxinformationindia.com/
            Signature
            """,
            "name": "BARACK OBAMA",
            "pan_number": None,
            "date_of_birth": None,
        },
    }

    for sample_name, sample in samples.items():
        fields = extract(sample["text"], "PAN Card")

        assert fields["name"]["value"] == sample["name"], sample_name

        assert fields.get("pan_number", {}).get("value") == (
            sample["pan_number"]
        ), sample_name

        assert fields.get("date_of_birth", {}).get("value") == (
            sample["date_of_birth"]
        ), sample_name

        assert "father_name" not in fields, sample_name



def test_pan_name_below_label_ignores_ocr_header():
    # New-style card: label on its own line, name below, header OCR'd as "GOVT. OFINDIA".
    text = """
    GOVT. OFINDIA
    INCOME TAX DEPARTMENT
    Permanent Account Number Card
    ABCDE1234F
    /Name
    SAMPLE MIDDLE NAME
    /Mother's Name
    SAMPLE MOTHER NAME
    Date of Birth
    01/01/1990
    """
    fields = extract(text, "PAN Card")

    assert fields["name"]["value"] == "SAMPLE MIDDLE NAME"


def test_pan_unlabelled_name_skips_ocr_header():
    text = """
    GOVT. OFINDIA
    INCOME TAX DEPARTMENT
    SAMPLE NAME
    ABCDE1234F
    """
    fields = extract(text, "PAN Card")

    assert fields["name"]["value"] == "SAMPLE NAME"


def test_aadhaar_name_taken_from_line_above_dob():
    # The Hindi header and Hindi name OCR as junk Latin text above the English name.
    text = """
    HRARRR
    Government of India
    Herra vat
    issued: 07/08/2017
    ARA Ae 3A
    Sample Middle Name
    A/DOB:01/01/1990
    /FEMALE
    XXXX-XXXX-1234
    """
    fields = extract(text, "Aadhaar Card")

    assert fields["name"]["value"] == "Sample Middle Name"
