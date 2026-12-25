import uuid
import os
import subprocess
import getpass

import pytest

from app.services import file_store


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(file_store, "FILES_DIR", tmp_path / "files")
    monkeypatch.setattr(file_store, "KEY_FILE", tmp_path / ".file_key")
    monkeypatch.setattr(file_store, "_fernet", None)
    monkeypatch.delenv("FILE_ENCRYPTION_KEY", raising=False)
    return tmp_path


def test_round_trip_is_encrypted_at_rest(store):
    doc_id = str(uuid.uuid4())
    content = b"%PDF-1.7 sample bytes"
    file_store.save(doc_id, content)

    raw = (store / "files" / f"{doc_id}.bin").read_bytes()
    assert content not in raw
    assert file_store.exists(doc_id)
    assert file_store.load(doc_id) == content


def test_key_file_is_owner_only(store):
    file_store.save(str(uuid.uuid4()), b"x")
    key_file = store / ".file_key"

    if os.name == "posix":
        assert key_file.stat().st_mode & 0o777 == 0o600
        return

    if os.name == "nt":
        result = subprocess.run(
            ["icacls", str(key_file)],
            check=True,
            capture_output=True,
            text=True,
        )
        acl = result.stdout
        assert "(I)" not in acl
        assert getpass.getuser().lower() in acl.lower()
        return

    pytest.fail(f"Unsupported platform for key permission test: {os.name}")


def test_delete_and_missing(store):
    doc_id = str(uuid.uuid4())
    file_store.save(doc_id, b"x")
    file_store.delete(doc_id)
    assert not file_store.exists(doc_id)
    assert file_store.load(doc_id) is None
    file_store.delete(doc_id)  # deleting twice is fine


def test_wrong_key_returns_none(store, monkeypatch):
    doc_id = str(uuid.uuid4())
    file_store.save(doc_id, b"secret")
    from cryptography.fernet import Fernet
    monkeypatch.setattr(file_store, "_fernet", Fernet(Fernet.generate_key()))
    assert file_store.load(doc_id) is None


@pytest.mark.parametrize("bad_id", ["../../etc/passwd", "", "abc", "a" * 36 + "/x"])
def test_ids_cannot_escape_the_files_directory(store, bad_id):
    assert file_store.load(bad_id) is None
    assert not file_store.exists(bad_id)
    with pytest.raises(ValueError):
        file_store.save(bad_id, b"x")
