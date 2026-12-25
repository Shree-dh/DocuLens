import sqlite3
from app.core.config import DATA_DIR

DB_PATH = DATA_DIR / "extractiq.db"


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn



def init_db():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS applications (
                id TEXT PRIMARY KEY,
                application_number TEXT UNIQUE NOT NULL,
                applicant_name TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'Open',
                created_at TEXT NOT NULL
            )
        """)

        app_columns = {
            row["name"]
            for row in db.execute("PRAGMA table_info(applications)").fetchall()
        }

        # Which document categories this application must provide.
        if "required_documents_json" not in app_columns:
            db.execute("ALTER TABLE applications ADD COLUMN required_documents_json TEXT")

        # Details the applicant declared (DOB, PAN, employer, ...) that the
        # uploaded documents are cross-verified against.
        if "applicant_details_json" not in app_columns:
            db.execute("ALTER TABLE applications ADD COLUMN applicant_details_json TEXT")

        if "confirmed_at" not in app_columns:
            db.execute("ALTER TABLE applications ADD COLUMN confirmed_at TEXT")

        if "confirmation_notes" not in app_columns:
            db.execute("ALTER TABLE applications ADD COLUMN confirmation_notes TEXT DEFAULT ''")

        db.execute("""
            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY,
                filename TEXT NOT NULL,
                document_type TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Needs review',
                confidence REAL NOT NULL DEFAULT 0,
                page_count INTEGER NOT NULL DEFAULT 0,
                fields_json TEXT NOT NULL,
                raw_text TEXT NOT NULL,
                warnings_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                reviewed_at TEXT,
                reviewer_notes TEXT DEFAULT ''
            )
        """)

        columns = {
            row["name"]
            for row in db.execute("PRAGMA table_info(documents)").fetchall()
        }

        if "application_id" not in columns:
            db.execute("""
                ALTER TABLE documents
                ADD COLUMN application_id TEXT
                REFERENCES applications(id) ON DELETE SET NULL
            """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_documents_application
            ON documents(application_id)
        """)

        if "file_hash" not in columns:
            db.execute("ALTER TABLE documents ADD COLUMN file_hash TEXT")

        # OCR details per document (older rows stay NULL and show as "—").
        if "ocr_confidence" not in columns:
            db.execute("ALTER TABLE documents ADD COLUMN ocr_confidence REAL")

        if "ocr_engines_json" not in columns:
            db.execute("ALTER TABLE documents ADD COLUMN ocr_engines_json TEXT")

        # The document slot the file was uploaded for (e.g. "PAN Card"), so a
        # wrong file in a slot can be flagged against what was classified.
        if "expected_type" not in columns:
            db.execute("ALTER TABLE documents ADD COLUMN expected_type TEXT")

        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_documents_file_hash
            ON documents(file_hash)
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_documents_created
            ON documents(created_at DESC)
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS document_verifications (
                id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL,
                overall_status TEXT NOT NULL,
                results_json TEXT NOT NULL,
                engine_version TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (document_id)
                    REFERENCES documents(id)
                    ON DELETE CASCADE
            )
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_verifications_document
            ON document_verifications(document_id, created_at DESC)
        """)
