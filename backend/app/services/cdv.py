
import re
from datetime import datetime

from app.services.repository import list_application_documents


# Only compare fields that are meaningful across these document types.
COMPARISON_RULES = {
    "name": ["PAN Card", "Aadhaar Card", "Bank Statement", "Salary Slip", "Form 16", "ITR"],
    "date_of_birth": ["PAN Card", "Aadhaar Card"],
    "pan_number": ["PAN Card", "Form 16", "ITR"],
    "address": ["Aadhaar Card", "Bank Statement"],
    "account_number": ["Bank Statement"],
    "ifsc": ["Bank Statement"],
    "employer_name": ["Salary Slip", "Form 16"],
    "gross_salary": ["Salary Slip", "Form 16"],
    "net_salary": ["Salary Slip"],
    "gross_total_income": ["Form 16", "ITR"],
    "taxable_income": ["Form 16", "ITR"],
    "tds": ["Form 16", "ITR"],
}

FIELD_LABELS = {
    "name": "Applicant Name",
    "date_of_birth": "Date of Birth",
    "pan_number": "PAN Number",
    "address": "Address",
    "account_number": "Bank Account Number",
    "ifsc": "IFSC Code",
    "employer_name": "Employer Name",
    "gross_salary": "Gross Salary",
    "net_salary": "Net Salary",
    "gross_total_income": "Gross Total Income",
    "taxable_income": "Taxable Income",
    "tds": "TDS",
}


def _get_value(field):
    if isinstance(field, dict):
        value = field.get("value")
    else:
        value = field

    if value is None:
        return None

    value = str(value).strip()
    return value or None


def _normalize(field_name, value):
    value = value.strip().casefold()

    if field_name in {"pan_number", "ifsc"}:
        return re.sub(r"\s+", "", value).upper()

    if field_name == "account_number":
        return re.sub(r"[\s-]", "", value)

    if field_name in {
        "gross_salary",
        "net_salary",
        "gross_total_income",
        "taxable_income",
        "tds",
    }:
        try:
            return str(round(float(value.replace(",", "").replace("₹", "")), 2))
        except ValueError:
            return re.sub(r"\s+", "", value)

    if field_name == "date_of_birth":
        for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y",
                    "%d/%m/%y", "%d-%m-%y", "%d.%m.%y"):
            try:
                return datetime.strptime(value, fmt).strftime("%Y-%m-%d")
            except ValueError:
                continue

    return re.sub(r"\s+", " ", value).strip(" ,.-")


def _compare_field(field_name, documents):
    allowed_types = COMPARISON_RULES[field_name]
    observations = []

    for document in documents:
        doc_type = document.get("document_type")

        if doc_type not in allowed_types:
            continue

        fields = document.get("fields") or {}
        raw_field = fields.get(field_name)
        value = _get_value(raw_field)

        if not value:
            continue

        observations.append({
            "document_id": document.get("id"),
            "filename": document.get("filename"),
            "document_type": doc_type,
            "value": value,
            "normalized": _normalize(field_name, value),
        })

    if len(observations) < 2:
        status = "insufficient_documents"
    else:
        unique_values = {item["normalized"] for item in observations}
        status = "match" if len(unique_values) == 1 else "mismatch"

    return {
        "field": field_name,
        "label": FIELD_LABELS.get(field_name, field_name),
        "status": status,
        "observations": [
            {
                "document_id": item["document_id"],
                "filename": item["filename"],
                "document_type": item["document_type"],
                "value": item["value"],
            }
            for item in observations
        ],
        "documents_compared": len(observations),
    }


def run_cdv(application_id):
    documents = list_application_documents(application_id)

    comparisons = [
        _compare_field(field_name, documents)
        for field_name in COMPARISON_RULES
    ]

    evaluated = [
        item for item in comparisons
        if item["status"] in {"match", "mismatch"}
    ]

    mismatches = sum(
        item["status"] == "mismatch" for item in evaluated
    )

    if not documents:
        overall_status = "no_documents"
    elif not evaluated:
        overall_status = "insufficient_data"
    elif mismatches:
        overall_status = "mismatch_found"
    else:
        overall_status = "consistent"

    return {
        "application_id": application_id,
        "documents_considered": len(documents),
        "overall_status": overall_status,
        "summary": {
            "fields_checked": len(evaluated),
            "matches": sum(
                item["status"] == "match" for item in evaluated
            ),
            "mismatches": mismatches,
            "insufficient_data": sum(
                item["status"] == "insufficient_documents"
                for item in comparisons
            ),
        },
        "comparisons": comparisons,
    }
