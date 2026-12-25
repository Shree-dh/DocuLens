import json
import uuid

from datetime import datetime, timezone

from app.core.database import connect
from app.services import file_store


SUPPORTED_DOCUMENT_TYPES = [
    "Aadhaar Card",
    "PAN Card",
    "Form 16",
    "Salary Slip",
    "Bank Statement",
    "ITR",
    "Electricity Bill",
]

DEFAULT_REQUIRED_DOCUMENTS = ["Aadhaar Card", "PAN Card", "Bank Statement", "Salary Slip"]


# Details entered on the loan application, checked against the documents.
APPLICANT_DETAIL_FIELDS = [
    "date_of_birth",
    "pan_number",
    "aadhaar_last4",
    "employer_name",
    "net_salary",
    "account_number",
    "ifsc",
]


def clean_applicant_details(details):
    return {
        key: str(value).strip()
        for key, value in (details or {}).items()
        if key in APPLICANT_DETAIL_FIELDS and value is not None and str(value).strip()
    }


def _next_application_number(db):
    """Next number in the 0001, 0002, ... sequence."""
    numbers = [
        int(row[0]) for row in db.execute("SELECT application_number FROM applications")
        if str(row[0]).isdigit()
    ]
    return f"{max(numbers, default=0) + 1:04d}"


def create_application(applicant_name="", required_documents=None, details=None):
    application_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    required = [
        t for t in (required_documents or DEFAULT_REQUIRED_DOCUMENTS)
        if t in SUPPORTED_DOCUMENT_TYPES
    ]
    required = list(dict.fromkeys(required)) or list(DEFAULT_REQUIRED_DOCUMENTS)

    with connect() as db:
        # BEGIN IMMEDIATE locks the database so two applications created at the
        # same moment cannot be given the same number.
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            """
            INSERT INTO applications (
                id, application_number, applicant_name, status, created_at,
                required_documents_json, applicant_details_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (application_id, _next_application_number(db), applicant_name, "Open", now,
             json.dumps(required), json.dumps(clean_applicant_details(details))),
        )

    return get_application(application_id)


def _serialize_application(row):
    application = dict(row)
    required_json = application.pop("required_documents_json", None)
    application["required_documents"] = (
        json.loads(required_json) if required_json else list(DEFAULT_REQUIRED_DOCUMENTS)
    )
    details_json = application.pop("applicant_details_json", None)
    application["applicant_details"] = json.loads(details_json) if details_json else {}
    application.setdefault("confirmation_notes", "")
    return application


def update_application_details(application_id, applicant_name, details):
    with connect() as db:
        db.execute(
            """
            UPDATE applications
            SET applicant_name = ?, applicant_details_json = ?
            WHERE id = ?
            """,
            (applicant_name, json.dumps(clean_applicant_details(details)), application_id),
        )

    return get_application(application_id)


def get_application(application_id):
    with connect() as db:
        row = db.execute(
            "SELECT * FROM applications WHERE id = ?",
            (application_id,),
        ).fetchone()

    return _serialize_application(row) if row else None


def list_applications():
    with connect() as db:
        rows = db.execute(
            """
            SELECT a.*, COUNT(d.id) AS document_count
            FROM applications a
            LEFT JOIN documents d ON d.application_id = a.id
            GROUP BY a.id
            ORDER BY a.created_at DESC
            """
        ).fetchall()

    return [_serialize_application(row) for row in rows]


def confirm_application(application_id, notes=""):
    now = datetime.now(timezone.utc).isoformat()

    with connect() as db:
        db.execute(
            """
            UPDATE applications
            SET status = 'Confirmed', confirmed_at = ?, confirmation_notes = ?
            WHERE id = ?
            """,
            (now, notes, application_id),
        )
        # Confirming the application signs off its documents, except any a
        # reviewer has already rejected.
        db.execute(
            """
            UPDATE documents
            SET status = 'Approved', reviewed_at = ?,
                reviewer_notes = CASE
                    WHEN COALESCE(reviewer_notes, '') = '' THEN 'Approved on application confirmation'
                    ELSE reviewer_notes
                END
            WHERE application_id = ? AND status != 'Rejected'
            """,
            (now, application_id),
        )

    return get_application(application_id)


def list_application_documents(application_id):
    with connect() as db:
        rows = db.execute(
            """
            SELECT * FROM documents
            WHERE application_id = ?
            ORDER BY created_at DESC
            """,
            (application_id,),
        ).fetchall()

    return [serialize(row, include_text=False) for row in rows]


def find_document_by_hash(file_hash, application_id=None):
    """The same file already uploaded to this application (or, for uploads
    outside any application, to another standalone upload). The same file in a
    different application is allowed."""
    if not file_hash:
        return None

    with connect() as db:
        row = db.execute(
            """
            SELECT id, filename, document_type, created_at
            FROM documents
            WHERE file_hash = ? AND application_id IS ?
            ORDER BY created_at ASC
            LIMIT 1
            """,
            (file_hash, application_id),
        ).fetchone()

    return dict(row) if row else None


def save_document(
    filename,
    doc_type,
    confidence,
    page_count,
    fields,
    raw_text,
    warnings,
    file_hash=None,
    application_id=None,
    ocr_confidence=None,
    ocr_engines=None,
    expected_type=None,
):
    doc_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()

    with connect() as db:
        db.execute(
            """
            INSERT INTO documents (
                id, filename, document_type, status, confidence,
                page_count, fields_json, raw_text, warnings_json,
                created_at, file_hash, application_id,
                ocr_confidence, ocr_engines_json, expected_type
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                doc_id,
                filename,
                doc_type,
                "Needs review",
                confidence,
                page_count,
                json.dumps(fields),
                raw_text,
                json.dumps(warnings),
                now,
                file_hash,
                application_id,
                ocr_confidence,
                json.dumps(ocr_engines) if ocr_engines is not None else None,
                expected_type,
            ),
        )

    return doc_id, now


def list_documents():
    with connect() as db:
        rows = db.execute(
            """
            SELECT d.*, a.applicant_name, a.application_number,
                   a.status AS application_status
            FROM documents d
            LEFT JOIN applications a ON a.id = d.application_id
            ORDER BY d.created_at DESC
            """
        ).fetchall()

    return [serialize(row, include_text=False) for row in rows]


def get_document(doc_id):
    with connect() as db:
        row = db.execute(
            "SELECT * FROM documents WHERE id = ?",
            (doc_id,),
        ).fetchone()

    return serialize(row) if row else None


def serialize(row, include_text=True):
    if not row:
        return None

    document = dict(row)
    document["fields"] = json.loads(document.pop("fields_json"))
    document["warnings"] = json.loads(document.pop("warnings_json"))

    engines_json = document.pop("ocr_engines_json", None)
    document["ocr_engines"] = json.loads(engines_json) if engines_json else []
    # Same value as `confidence`, under the name the upload response uses.
    document["average_confidence"] = document.get("confidence")
    document["has_original_file"] = file_store.exists(document["id"])

    if not include_text:
        document.pop("raw_text", None)

    return document


def update_document(doc_id, status, fields=None, notes=""):
    if status not in {"Needs review", "Approved", "Rejected"}:
        raise ValueError("Invalid review status")

    with connect() as db:
        row = db.execute(
            "SELECT fields_json FROM documents WHERE id = ?",
            (doc_id,),
        ).fetchone()

        if not row:
            return False

        field_json = json.dumps(
            fields if fields is not None else json.loads(row["fields_json"])
        )

        db.execute(
            """
            UPDATE documents
            SET status = ?, fields_json = ?, reviewer_notes = ?, reviewed_at = ?
            WHERE id = ?
            """,
            (
                status,
                field_json,
                notes,
                datetime.now(timezone.utc).isoformat(),
                doc_id,
            ),
        )

    return True


def delete_document(doc_id):
    with connect() as db:
        cursor = db.execute(
            "DELETE FROM documents WHERE id = ?",
            (doc_id,),
        )

    return cursor.rowcount > 0
