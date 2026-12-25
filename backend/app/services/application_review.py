"""Decide whether a loan application is backed by its documents and can be confirmed.

Each required document slot is checked for:
  * presence (a file was uploaded for the slot),
  * type match (the classifier agrees the file is the document the slot asks for),
  * the per-document verification report (IDVE),
  * the reviewer's decision (a rejected document blocks confirmation).

The details entered on the application (name, DOB, PAN, Aadhaar, employer,
salary, bank account) are then cross-verified against every uploaded document
that carries them. Fields the applicant did not declare fall back to the
document-to-document comparison (CDV).

Problems are split into *blockers* (confirmation is refused) and *warnings*
(confirmation is allowed once the reviewer acknowledges them), because the OCR
and rule-based extraction behind the warnings can be wrong.
"""

import re
from datetime import datetime

from app.services.cdv import run_cdv
from app.services.repository import get_application, list_application_documents
from app.services.verification.repository import get_latest_verification


def _norm_name(value):
    # Case is kept: names must match the Aadhaar card's capitalisation exactly.
    value = re.sub(r"[^A-Za-z ]", " ", str(value or ""))
    return " ".join(value.split())


def _field_value(fields, key):
    raw = (fields or {}).get(key)
    if isinstance(raw, dict):
        raw = raw.get("value")
    return str(raw).strip() if raw not in (None, "") else ""


def _names_match(applicant, extracted):
    a, b = _norm_name(applicant), _norm_name(extracted)
    if not a or not b:
        return True
    # The full name, in the same order, as printed on the Aadhaar card.
    # Capitalisation must match; spacing and punctuation are ignored;
    # a missing middle name is a mismatch.
    return a == b


# ---------------------------------------------------------------------------
# Application details vs documents
# ---------------------------------------------------------------------------

def _digits(value):
    return re.sub(r"\D", "", str(value or ""))


def _date(value):
    value = str(value or "").strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%d-%m-%y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def _code(value):
    return re.sub(r"[\s-]", "", str(value or "")).upper()


def _amount(value):
    try:
        return float(re.sub(r"[^\d.]", "", str(value or "")))
    except ValueError:
        return None


def _match_dob(entered, found):
    a, b = _date(entered), _date(found)
    return a is not None and a == b


def _match_aadhaar(entered, found):
    return len(_digits(entered)) >= 4 and _digits(entered)[-4:] == _digits(found)[-4:]


def _match_account(entered, found):
    entered_digits, found_raw = _digits(entered), str(found or "")
    if re.search(r"[X*]", found_raw, re.I):
        # Masked on the statement (e.g. XXXXXX1234): compare the visible tail.
        visible = _digits(found_raw.split(re.findall(r"[X*]", found_raw, re.I)[-1])[-1])
        return bool(visible) and entered_digits.endswith(visible)
    return bool(entered_digits) and entered_digits == _digits(found_raw)


def _match_employer(entered, found):
    a = re.sub(r"[^a-z0-9]", "", entered.casefold())
    b = re.sub(r"[^a-z0-9]", "", found.casefold())
    return bool(a and b) and (a in b or b in a)


def _match_salary(entered, found):
    a, b = _amount(entered), _amount(found)
    # Allow 5% for rounding / a month with a small variation.
    return bool(a and b) and abs(a - b) <= 0.05 * a



# field -> (label, document field, documents that carry it, matcher, blocks confirmation on mismatch)
DETAIL_RULES = {
    # The applicant's name is verified against the Aadhaar card only.
    "applicant_name": ("Applicant name", "name", ["Aadhaar Card"], _names_match, True),
    "date_of_birth": ("Date of birth", "date_of_birth", ["PAN Card", "Aadhaar Card"], _match_dob, True),
    "pan_number": ("PAN", "pan_number", ["PAN Card", "Form 16", "ITR"], lambda a, b: _code(a) == _code(b), True),
    "aadhaar_last4": ("Aadhaar (last 4 digits)", "aadhaar_last4", ["Aadhaar Card"], _match_aadhaar, True),
    "employer_name": ("Employer", "employer_name", ["Salary Slip", "Form 16"], _match_employer, False),
    "net_salary": ("Monthly net salary", "net_salary", ["Salary Slip"], _match_salary, False),
    "account_number": ("Bank account number", "account_number", ["Bank Statement"], _match_account, True),
    "ifsc": ("IFSC", "ifsc", ["Bank Statement"], lambda a, b: _code(a) == _code(b), True),
}

CDV_FIELD_FOR_DETAIL = {
    "applicant_name": "name", "date_of_birth": "date_of_birth", "pan_number": "pan_number",
    "employer_name": "employer_name", "net_salary": "net_salary",
    "account_number": "account_number", "ifsc": "ifsc",
}


def _phrase(label):
    """'Date of birth' -> 'date of birth', but keep acronyms like 'PAN' and 'IFSC'."""
    return label if label.split()[0].isupper() else label[0].lower() + label[1:]


def verify_application_details(application, documents):
    """Compare each detail entered on the application with the uploaded documents."""
    entered = {"applicant_name": application.get("applicant_name", ""), **application.get("applicant_details", {})}
    results = []

    for key, (label, doc_field, sources, matcher, blocking) in DETAIL_RULES.items():
        value = str(entered.get(key) or "").strip()
        if not value:
            continue

        source_docs = [d for d in documents if d["document_type"] in sources]
        observations = []
        for doc in source_docs:
            found = _field_value(doc.get("fields"), doc_field)
            if found:
                observations.append({
                    "document_id": doc["id"],
                    "document_type": doc["document_type"],
                    "value": found,
                    "matches": bool(matcher(value, found)),
                })

        if not source_docs:
            status = "no_source"
            message = f"No uploaded document carries the {_phrase(label)}, so it could not be verified."
        elif not observations:
            status = "not_found"
            message = (
                f"The {_phrase(label)} could not be read from "
                f"{', '.join(sorted({d['document_type'] for d in source_docs}))}. Check it manually."
            )
        elif all(o["matches"] for o in observations):
            status = "verified"
            message = f"{label} matches {', '.join(o['document_type'] for o in observations)}."
        else:
            status = "mismatch"
            wrong = [o for o in observations if not o["matches"]]
            message = f"{label} entered ('{value}') does not match " + "; ".join(
                f"{o['document_type']} ('{o['value']}')" for o in wrong
            ) + "."
            if key == "applicant_name" and any(
                _norm_name(value).casefold() == _norm_name(o["value"]).casefold() for o in wrong
            ):
                message += " Only the capitalisation differs; enter the name exactly as printed."

        results.append({
            "field": key,
            "label": label,
            "entered": value,
            "status": status,
            "blocking": blocking and status == "mismatch",
            "message": message,
            "observations": observations,
        })

    return results


def _slot_document(slot_type, documents):
    """Latest document uploaded for this slot (falls back to classified type)."""
    for doc in documents:  # documents are newest first
        if doc.get("expected_type") == slot_type:
            return doc
    for doc in documents:
        if not doc.get("expected_type") and doc.get("document_type") == slot_type:
            return doc
    return None


def check_document(doc, slot_type):
    blockers, warnings = [], []

    if doc["document_type"] != slot_type:
        blockers.append(
            f"This file was read as '{doc['document_type']}', not '{slot_type}'. "
            "Upload the correct document."
        )

    if doc.get("status") == "Rejected":
        blockers.append("A reviewer rejected this document.")

    verification = get_latest_verification(doc["id"])
    verification_status = (verification or {}).get("overall_status", "not_available")

    if verification_status == "failed":
        blockers.append("Document verification failed. Upload a clean copy.")
    elif verification_status == "warning":
        modules = (verification or {}).get("modules", {})
        flagged = [
            name.replace("_", " ")
            for name, module in modules.items()
            if isinstance(module, dict)
            and module.get("overall_status") in ("warning", "failed", "error", "incomplete")
        ]
        warnings.append(
            "Verification raised warnings"
            + (f" ({', '.join(flagged)})" if flagged else "")
            + ". Check the document before confirming."
        )
    elif verification_status == "not_available":
        warnings.append("No verification report is stored for this document.")

    if blockers:
        state = "failed"
    elif warnings:
        state = "warning"
    else:
        state = "verified"

    return {
        "state": state,
        "verification_status": verification_status,
        "blockers": blockers,
        "warnings": warnings,
    }


def application_readiness(application_id):
    application = get_application(application_id)
    if not application:
        return None

    documents = list_application_documents(application_id)

    slots = []
    blockers, warnings = [], []

    for slot_type in application["required_documents"]:
        doc = _slot_document(slot_type, documents)

        if not doc:
            slots.append({"document_type": slot_type, "state": "missing", "document": None,
                          "blockers": ["Not uploaded yet."], "warnings": []})
            blockers.append(f"{slot_type}: not uploaded.")
            continue

        result = check_document(doc, slot_type)
        slots.append({"document_type": slot_type, "document": doc, **result})
        blockers += [f"{slot_type}: {b}" for b in result["blockers"]]
        warnings += [f"{slot_type}: {w}" for w in result["warnings"]]

    slot_documents = [s["document"] for s in slots if s.get("document")]
    detail_checks = verify_application_details(application, slot_documents)
    for check in detail_checks:
        if check["blocking"]:
            blockers.append(check["message"])
        elif check["status"] != "verified":
            warnings.append(check["message"])

    # Document-to-document comparison only for details the applicant didn't declare
    # (declared ones were just checked against the application itself).
    declared = {CDV_FIELD_FOR_DETAIL[c["field"]] for c in detail_checks if c["field"] in CDV_FIELD_FOR_DETAIL}
    cdv = run_cdv(application_id)
    cdv["comparisons"] = [c for c in cdv["comparisons"] if c["field"] not in declared]
    for comparison in cdv["comparisons"]:
        if comparison["status"] == "mismatch":
            values = "; ".join(
                f"{o['document_type']}: {o['value']}" for o in comparison["observations"]
            )
            warnings.append(f"{comparison['label']} differs across documents ({values}).")

    confirmed = application["status"] == "Confirmed"

    if confirmed:
        stage = "confirmed"
    elif any(s["state"] == "missing" for s in slots):
        stage = "awaiting_documents"
    elif blockers:
        stage = "action_required"
    elif warnings:
        stage = "review_warnings"
    else:
        stage = "ready"

    return {
        "application": application,
        "stage": stage,
        "slots": slots,
        "documents": documents,
        "blockers": blockers,
        "warnings": warnings,
        "detail_checks": detail_checks,
        "cdv": cdv,
        "can_confirm": not confirmed and not blockers,
        "requires_acknowledgement": bool(warnings),
    }
