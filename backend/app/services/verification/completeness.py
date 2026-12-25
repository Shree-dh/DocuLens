
REQUIRED_FIELDS = {
    "Aadhaar Card": [
        "name",
        "date_of_birth",
        "aadhaar_last4",
    ],
    "PAN Card": [
        "name",
        "pan_number",
    ],
    "Salary Slip": [
        "name",
        "gross_salary",
        "net_salary",
    ],
    "Bank Statement": [
        "account_number",
        "transaction_rows",
    ],
    "Form 16": [
        "pan_number",
        "assessment_year",
        "employer_name",
        "gross_total_income",
    ],
    "ITR": [
        "pan_number",
        "assessment_year",
        "gross_total_income",
        "taxable_income",
    ],
    "Electricity Bill": [
        "consumer_number",
        "bill_amount",
    ],
}


def verify_completeness(doc_type: str, fields: dict) -> dict:
    """
    Check whether expected fields are available
    for the classified document type.
    """

    required = REQUIRED_FIELDS.get(doc_type)

    # No predefined rules for unknown document types
    if required is None:
        return {
            "overall_status": "not_applicable",
            "document_type": doc_type,
            "completeness_score": None,
            "required_fields": [],
            "present_fields": [],
            "missing_fields": [],
            "uncertain_fields": [],
            "checks": [],
        }

    present_fields = []
    missing_fields = []
    uncertain_fields = []
    checks = []

    for field_name in required:
        field = fields.get(field_name)

        if not isinstance(field, dict) or field.get("value") in (None, "", []):
            missing_fields.append(field_name)

            checks.append({
                "field": field_name,
                "status": "missing",
                "message": f"Required field '{field_name}' was not extracted.",
            })

            continue

        confidence = field.get("confidence", 0)

        if confidence < 0.65:
            uncertain_fields.append(field_name)

            checks.append({
                "field": field_name,
                "status": "uncertain",
                "confidence": confidence,
                "message": f"Field '{field_name}' requires manual verification.",
            })

        else:
            present_fields.append(field_name)

            checks.append({
                "field": field_name,
                "status": "present",
                "confidence": confidence,
                "message": f"Field '{field_name}' was extracted.",
            })

    total = len(required)

    score = round(
        (len(present_fields) + len(uncertain_fields)) / total * 100,
        2,
    ) if total else 100.0

    if missing_fields:
        overall_status = "incomplete"
    elif uncertain_fields:
        overall_status = "warning"
    else:
        overall_status = "passed"

    return {
        "overall_status": overall_status,
        "document_type": doc_type,
        "completeness_score": score,
        "required_fields": required,
        "present_fields": present_fields,
        "missing_fields": missing_fields,
        "uncertain_fields": uncertain_fields,
        "checks": checks,
    }
