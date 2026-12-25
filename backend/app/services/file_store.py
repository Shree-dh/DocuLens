"""Encrypted storage for original uploaded files.

Files are encrypted with Fernet (AES-128-CBC + HMAC-SHA256) and written to
data/files/<document_id>.bin, so reviewers can see the source document while
reviewing. The key comes from FILE_ENCRYPTION_KEY; if that is unset, a key is
generated once into data/.file_key for local development.

Losing the key makes every stored file unreadable. For production, set
FILE_ENCRYPTION_KEY from a secrets manager and back it up.
"""

import logging
import os
import re
import getpass
import subprocess
import threading
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import DATA_DIR

log = logging.getLogger(__name__)

FILES_DIR = DATA_DIR / "files"
KEY_FILE = DATA_DIR / ".file_key"

_fernet: Fernet | None = None
_lock = threading.Lock()


def _restrict_key_permissions(path: Path) -> None:
    if os.name == "posix":
        os.chmod(path, 0o600)
        return

    if os.name != "nt":
        return

    try:
        username = getpass.getuser()
        subprocess.run(
            [
                "icacls",
                str(path),
                "/inheritance:r",
                "/grant:r",
                f"{username}:(R,W)",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        raise RuntimeError(f"Could not restrict encryption-key permissions: {exc}") from exc


def _load_key() -> bytes:
    env_key = os.getenv("FILE_ENCRYPTION_KEY", "").strip()
    if env_key:
        return env_key.encode()

    if KEY_FILE.exists():
        return KEY_FILE.read_bytes().strip()

    key = Fernet.generate_key()
    KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
    # Create with owner-only permissions; refuse to overwrite an existing key.
    fd = os.open(KEY_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(key)
    try:
        _restrict_key_permissions(KEY_FILE)
    except Exception:
        KEY_FILE.unlink(missing_ok=True)
        raise
    log.warning(
        "FILE_ENCRYPTION_KEY is not set; generated a development key at %s. "
        "Back it up: stored files cannot be read without it.", KEY_FILE,
    )
    return key


def _cipher() -> Fernet:
    global _fernet
    if _fernet is None:
        with _lock:
            if _fernet is None:
                _fernet = Fernet(_load_key())
    return _fernet


def _path(document_id: str) -> Path:
    # Document ids are UUIDs; reject anything else so ids can't escape FILES_DIR.
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", document_id or ""):
        raise ValueError("Invalid document id.")
    return FILES_DIR / f"{document_id}.bin"


def save(document_id: str, content: bytes) -> None:
    FILES_DIR.mkdir(parents=True, exist_ok=True)
    path = _path(document_id)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(_cipher().encrypt(content))
    tmp.replace(path)


def exists(document_id: str) -> bool:
    try:
        return _path(document_id).exists()
    except ValueError:
        return False


def load(document_id: str) -> bytes | None:
    """Decrypted file bytes, or None if there is no stored file."""
    try:
        path = _path(document_id)
    except ValueError:
        return None
    if not path.exists():
        return None
    try:
        return _cipher().decrypt(path.read_bytes())
    except InvalidToken:
        log.error("Stored file for %s could not be decrypted (wrong key?).", document_id)
        return None


def delete(document_id: str) -> None:
    try:
        _path(document_id).unlink(missing_ok=True)
    except ValueError:
        pass
def encrypt_bytes(content: bytes) -> bytes:
    """Encrypt bytes using the existing application Fernet key."""
    return _cipher().encrypt(content)


def decrypt_bytes(content: bytes) -> bytes:
    """Decrypt bytes using the existing application Fernet key."""
    return _cipher().decrypt(content)
