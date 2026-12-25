import re
from datetime import datetime

from app.services.id_checks import aadhaar_valid, pan_holder_type

PATTERNS = {
    "pan_number": r"\b[A-Z]{5}[0-9]{4}[A-Z]\b",
    "ifsc": r"\b[A-Z]{4}0[A-Z0-9]{6}\b",
    "email": r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
    "phone": r"(?<!\d)(?:\+91[- ]?)?[6-9]\d{9}(?!\d)",
    "date": r"\b(?:0?[1-9]|[12]\d|3[01])[-/.](?:0?[1-9]|1[0-2])[-/.](?:19|20)?\d{2}\b",
}

LABELS = {
    "name": [r"(?:name|employee name|name of assessee|name of taxpayer)\s*[:\-]\s*([A-Z][A-Z .'-]{2,})"],
    "date_of_birth": [r"(?:date of birth|dob|birth)\s*[:\-]\s*([0-9./-]{6,10})"],
"father_name": [
    r"(?:father'?s name|father name|son of|daughter of)\s*[:\-]?\s*([A-Z][A-Z .'-]{2,})"
],
"address": [r"(?:address|residential address)\s*[:\-]\s*(.{8,120})"],
    "pin_code": [
        r"(?:pin code|pincode|postal code|zip code)\s*[:#-]?\s*([1-9][0-9]{5})"
    ],
"account_number": [r"(?:account no\.?|a/c no\.?|account number)\s*[:\-]?\s*([0-9X* -]{6,24})"],
    "financial_year": [r"(?:financial year|fy)\s*[:\-]?\s*((?:20)?\d{2}\s*[-–/]\s*(?:20)?\d{2})"],
    "assessment_year": [r"(?:assessment year|ay)\s*[:\-]?\s*((?:20)?\d{2}\s*[-–/]\s*(?:20)?\d{2})"],
    "gross_salary": [r"(?:gross salary|gross earnings)\s*[:₹ ]+([0-9,]+(?:\.\d{2})?)"],
    "net_salary": [r"(?:net salary|net pay|take home)\s*[:₹ ]+([0-9,]+(?:\.\d{2})?)"],
    "gross_total_income": [r"gross total income\s*[:₹ ]+([0-9,]+(?:\.\d{2})?)"],
    "taxable_income": [r"(?:total taxable income|taxable income)\s*[:₹ ]+([0-9,]+(?:\.\d{2})?)"],
    "tds": [r"(?:total tds|tax deducted at source|tds)\s*[:₹ ]+([0-9,]+(?:\.\d{2})?)"],
    "bill_amount": [r"(?:total amount|bill amount|amount payable)\s*[:₹ ]+([0-9,]+(?:\.\d{2})?)"],
    "consumer_number": [r"(?:consumer number|consumer no\.?|consumer id)\s*[:#-]?\s*([A-Z0-9/-]{5,25})"],
    "employer_name": [r"(?:employer name|name of employer)\s*[:\-]\s*(.{3,80})"],
    "bank_name": [r"\b([A-Z][A-Za-z &]+ Bank)\b"],
}

def _field(value, confidence, source="regex", masked=False):
    return {"value": value.strip() if isinstance(value, str) else value, "confidence": round(confidence, 2), "source": source, "masked": masked}

def extract(text: str, doc_type: str) -> dict:
    upper = text.upper()
    fields = {}
    for key, pattern in PATTERNS.items():
        match = re.search(pattern, upper if key in {"pan_number", "ifsc", "email"} else text, re.I if key in {"email"} else 0)
        if match:
            value = match.group(0).strip()
            if key == "email": value = value.lower()
            fields[key] = _field(value, 0.88, "regex")
    for key, patterns in LABELS.items():
        for pattern in patterns:
            m = re.search(pattern, text, re.I | re.M)
            if m and key not in fields:
                value = re.sub(r"\s+", " ", m.group(1)).strip(" :-\n")
                if value:
                    fields[key] = _field(value[:180], 0.78, "label")
                    break

    # PAN 4th character = holder (taxpayer) status. Kept as its own field so it
    # can map onto the customer type when this is merged into the DSA software.
    if "pan_number" in fields:
        holder = pan_holder_type(fields["pan_number"]["value"])
        if holder:
            code, label = holder
            fields["pan_holder_type"] = _field(
                label, fields["pan_number"]["confidence"], "pan-4th-character"
            )
            fields["pan_holder_type"]["code"] = code

    # PAN name extraction when the name has no "Name:" label
    if doc_type == "PAN Card" and "name" not in fields:
        # Header/boilerplate fragments. Matched as substrings of the squashed,
        # letters-only line so OCR joins like "GOVT. OFINDIA" are still caught.
        header_fragments = (
            "GOVT", "GOVERNMENT", "INDIA", "INCOME", "TAX", "DEPARTMENT",
            "PERMANENT", "ACCOUNT", "NUMBER", "CARD", "SIGNATURE", "SIGNED",
            "VALID", "BIRTH", "APPLICATION", "PHYSICALLY", "DIGITAL",
        )

        def _looks_like_name(candidate):
            squashed = re.sub(r"[^A-Z]", "", candidate.upper())
            return (
                len(candidate.split()) >= 2
                and len(candidate) <= 60
                and re.fullmatch(r"[A-Za-z][A-Za-z .'-]+", candidate) is not None
                and not any(fragment in squashed for fragment in header_fragments)
            )

        lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
        lines = [line for line in lines if line]

        # New-style PAN cards print the label ("नाम / Name") on its own line
        # with the holder's name on the line below it.
        holder_label = re.compile(r"^(?:.*/)?\s*name\s*[:\-]?\s*$", re.I)
        relative_label = re.compile(r"father|mother|parent", re.I)
        for index, line in enumerate(lines):
            if holder_label.match(line) and not relative_label.search(line):
                following = lines[index + 1] if index + 1 < len(lines) else ""
                if _looks_like_name(following):
                    fields["name"] = _field(following, 0.80, "pan-name-label")
                break

        # Older cards have no label: take the first name-like line.
        if "name" not in fields:
            for candidate in lines:
                if _looks_like_name(candidate):
                    fields["name"] = _field(candidate, 0.70, "pan-name-pattern")
                    break

    # PAN Card: extract father's name only when explicitly labelled.
    # Do not infer it from neighbouring name lines.
    if doc_type == "PAN Card" and "father_name" not in fields:

        father_patterns = [
            r"father'?s\s+name\s*[:\-]\s*([A-Z][A-Z .'-]{2,})",
            r"father\s+name\s*[:\-]\s*([A-Z][A-Z .'-]{2,})",
            r"son\s+of\s*[:\-]?\s*([A-Z][A-Z .'-]{2,})",
            r"daughter\s+of\s*[:\-]?\s*([A-Z][A-Z .'-]{2,})",
        ]

        for pattern in father_patterns:
            match = re.search(pattern, text, re.IGNORECASE)

            if match:
                candidate = re.sub(
                    r"\s+", " ", match.group(1)
                ).strip()

                if (
                    len(candidate.split()) >= 2
                    and not re.search(r"\d", candidate)
                ):
                    fields["father_name"] = _field(
                        candidate, 0.85, "pan-father-label"
                    )
                    break


    # PAN Card: map extracted date to date_of_birth
    if doc_type == "PAN Card":
        if "date" in fields and "date_of_birth" not in fields:
            fields["date_of_birth"] = fields.pop("date")

# Aadhaar name extraction when the name has no explicit label
    if doc_type == "Aadhaar Card" and "name" not in fields:
        header_fragments = (
            "GOVERNMENT", "GOVT", "INDIA", "AADHAAR", "UNIQUE", "IDENTIFICATION",
            "AUTHORITY", "ISSUED", "DOB", "BIRTH", "MALE", "FEMALE", "PROOF",
            "IDENTITY", "CITIZENSHIP", "VERIFICATION", "ENROL",
        )

        def _looks_like_name(candidate):
            squashed = re.sub(r"[^A-Z]", "", candidate.upper())
            return (
                len(candidate.split()) >= 2
                and len(candidate) <= 60
                and re.fullmatch(r"[A-Za-z][A-Za-z .'-]+", candidate) is not None
                and not re.search(r"\b[SDWC]/O\b", candidate, re.I)
                and not any(fragment in squashed for fragment in header_fragments)
            )

        lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
        lines = [line for line in lines if line]

        # Aadhaar prints the holder's name (Hindi, then English) directly above
        # the DOB / Year of Birth line. The Hindi lines OCR as junk like
        # "Herra vat", so search upwards from the DOB line instead of downwards
        # from the header.
        dob_line = next(
            (i for i, line in enumerate(lines)
             if re.search(r"\bDOB\b|date of birth|year of birth|\bYOB\b", line, re.I)),
            None,
        )
        if dob_line is not None:
            for candidate in reversed(lines[max(0, dob_line - 3):dob_line]):
                if _looks_like_name(candidate):
                    fields["name"] = _field(candidate, 0.80, "aadhaar-name-above-dob")
                    break

        if "name" not in fields:
            for candidate in lines:
                if _looks_like_name(candidate):
                    fields["name"] = _field(candidate, 0.70, "aadhaar-name-pattern")
                    break

    # Aadhaar extraction only for Aadhaar Card documents
    if doc_type == "Aadhaar Card":
        candidates = [
            "".join(m.groups())
            for m in re.finditer(
                r"(?<!\d)(\d{4})[ -]?(\d{4})[ -]?(\d{4})(?!\d)",
                text
            )
        ]

        if candidates:
            # Check the full number before masking it: prefer a candidate that
            # passes the Verhoeff check digit (VIDs, phone fragments and OCR
            # misreads usually don't). Only the result is stored, never the number.
            valid = [c for c in candidates if aadhaar_valid(c)]
            digits = valid[0] if valid else candidates[0]
            fields["aadhaar_last4"] = _field(
                "XXXX-XXXX-" + digits[-4:],
                0.9 if valid else 0.6,
                "regex",
                True
            )
            fields["aadhaar_last4"]["checksum_valid"] = bool(valid)
    if doc_type == "Bank Statement":
        rows = []

        transaction_pattern = re.compile(
            r"(\d{1,2}[-/ ]\w{3}[-/ ]\d{2,4})"
            r"\s+(.+?)"
            r"\s+([0-9,]+\.\d{2})"
            r"\s+([0-9,]+\.\d{2})\s*$"
        )

        for line in text.splitlines():
            match = transaction_pattern.search(line.strip())

            if not match:
                continue

            transaction_date = match.group(1)
            description = match.group(2).strip()
            debit = match.group(3).replace(",", "")
            credit = match.group(4).replace(",", "")

            if not description:
                continue

            rows.append({
                "date": transaction_date,
                "description": description,
                "debit": debit,
                "credit": credit,
            })

        valid_rows = len(rows)

        transaction_confidence = (
            0.75 if valid_rows > 0 else 0.0
        )

        fields["transaction_rows"] = _field(
            rows[:500],
            transaction_confidence,
            "validated-line-pattern",
        )

    return fields
