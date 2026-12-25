from app.core import database
from app.services import repository


def test_same_file_blocked_only_within_one_application(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.init_db()
    first = repository.create_application("Sample Name")["id"]
    second = repository.create_application("Sample Name")["id"]
    repository.save_document("pan.png", "PAN Card", 0.9, 1, {}, "", [],
                             file_hash="abc", application_id=first)

    assert repository.find_document_by_hash("abc", first) is not None
    assert repository.find_document_by_hash("abc", second) is None
    assert repository.find_document_by_hash("abc", None) is None


def test_application_numbers_are_generated_in_sequence(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.init_db()
    numbers = [repository.create_application("Sample Name")["application_number"] for _ in range(3)]

    assert numbers == ["0001", "0002", "0003"]
