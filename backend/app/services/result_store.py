
"""Encrypted OCR result storage in MinIO."""

import io
import json
import logging

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.core.config import (
    MINIO_ACCESS_KEY,
    MINIO_BUCKET,
    MINIO_ENDPOINT,
    MINIO_SECRET_KEY,
)
from app.services.file_store import encrypt_bytes, decrypt_bytes

log = logging.getLogger(__name__)

# Backwards-compatible names for callers that import these constants.
ENDPOINT = MINIO_ENDPOINT
ACCESS_KEY = MINIO_ACCESS_KEY
SECRET_KEY = MINIO_SECRET_KEY
BUCKET = MINIO_BUCKET

_client = None
_client_config = None


def _runtime_config() -> tuple[str, str, str, str]:
    return (
        MINIO_ENDPOINT,
        MINIO_ACCESS_KEY,
        MINIO_SECRET_KEY,
        MINIO_BUCKET,
    )


def _get_client():
    """Create the MinIO S3 client once."""
    global _client, _client_config

    endpoint, access_key, secret_key, _ = _runtime_config()
    config_key = (endpoint, access_key, secret_key)
    if _client is None or _client_config != config_key:
        if not access_key or not secret_key:
            raise RuntimeError("MinIO credentials are missing.")

        _client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name="us-east-1",
            config=Config(s3={"addressing_style": "path"}),
        )
        _client_config = config_key

    return _client


def save_result(document_id: str, payload: dict) -> str:
    """Encrypt and upload an OCR result as JSON."""
    object_key = f"ocr-results/{document_id}.json.enc"
    _, _, _, bucket = _runtime_config()

    payload = dict(payload)
    payload["minio_result_stored"] = True
    payload["minio_result_key"] = object_key

    try:
        json_bytes = json.dumps(
            payload,
            ensure_ascii=True,
            default=str,
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeError) as exc:
        raise RuntimeError(f"OCR result JSON serialization failed: {exc}") from exc

    encrypted_data = encrypt_bytes(json_bytes)

    try:
        _get_client().put_object(
            Bucket=bucket,
            Key=object_key,
            Body=io.BytesIO(encrypted_data),
            ContentType="application/octet-stream",
        )
    except Exception as exc:
        log.exception(
            "MinIO put_object failed for document %s, key %s: %s",
            document_id,
            object_key,
            exc,
        )
        raise

    log.info("Encrypted OCR result uploaded for document %s", document_id)
    return object_key


def get_result(document_id: str) -> dict | None:
    """Download and decrypt an OCR result."""
    object_key = f"ocr-results/{document_id}.json.enc"
    _, _, _, bucket = _runtime_config()

    try:
        response = _get_client().get_object(Bucket=bucket, Key=object_key)
        encrypted_data = response["Body"].read()
        json_bytes = decrypt_bytes(encrypted_data)
        return json.loads(json_bytes.decode("utf-8"))
    except ClientError as exc:
        error = exc.response.get("Error", {})
        code = str(error.get("Code", "")).lower()
        status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        if code in {"nosuchkey", "nostorageclass", "404"} or status == 404:
            return None
        log.exception(
            "MinIO get_object failed for document %s, key %s: %s",
            document_id,
            object_key,
            exc,
        )
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        log.exception(
            "Encrypted MinIO result for document %s could not be decoded: %s",
            document_id,
            exc,
        )
        raise RuntimeError(
            f"Encrypted OCR result decoding failed for document {document_id}: {exc}"
        ) from exc
    except Exception as exc:
        log.exception(
            "Encrypted MinIO result download/decryption failed for document %s, key %s: %s",
            document_id,
            object_key,
            exc,
        )
        raise


def delete_result(document_id: str) -> None:
    """Delete an OCR result from MinIO."""
    object_key = f"ocr-results/{document_id}.json.enc"
    _, _, _, bucket = _runtime_config()

    _get_client().delete_object(
        Bucket=bucket,
        Key=object_key,
    )
