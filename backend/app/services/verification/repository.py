
import json
import uuid

from datetime import datetime, timezone

from app.core.database import connect


ENGINE_VERSION = "1.0.0"


def save_verification(document_id, verification_result):
    verification_id = str(uuid.uuid4())
    created_at = datetime.now(timezone.utc).isoformat()

    with connect() as db:
        db.execute(
            """
            INSERT INTO document_verifications (
                id,
                document_id,
                overall_status,
                results_json,
                engine_version,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                verification_id,
                document_id,
                verification_result["overall_status"],
                json.dumps(verification_result),
                ENGINE_VERSION,
                created_at,
            ),
        )

    return {
        "id": verification_id,
        "document_id": document_id,
        "overall_status": verification_result["overall_status"],
        "engine_version": ENGINE_VERSION,
        "created_at": created_at,
    }


def get_latest_verification(document_id):
    with connect() as db:
        row = db.execute(
            """
            SELECT *
            FROM document_verifications
            WHERE document_id = ?
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (document_id,),
        ).fetchone()

    if not row:
        return None

    result = dict(row)
    result["results"] = json.loads(result.pop("results_json"))

    return result


def list_verifications(document_id):
    with connect() as db:
        rows = db.execute(
            """
            SELECT *
            FROM document_verifications
            WHERE document_id = ?
            ORDER BY created_at DESC
            """,
            (document_id,),
        ).fetchall()

    results = []

    for row in rows:
        item = dict(row)
        item["results"] = json.loads(item.pop("results_json"))
        results.append(item)

    return results
