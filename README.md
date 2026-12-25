# DocuLens

DocuLens is a local document-processing application that extracts text from PDF and image files using OCR, identifies document fields, and provides review and verification workflows. It includes a Vue frontend and FastAPI backend with SQLite persistence and optional S3-compatible MinIO storage for encrypted OCR results.

## Key features

- Upload PDF, PNG, JPG, JPEG, and WEBP documents
- OCR using RapidOCR or Tesseract
- Extract text and document-specific fields
- Document classification and rule-based field extraction
- Document quality and verification checks
- Human review, correction, and document status updates
- SQLite document/application persistence
- Optional encrypted OCR-result storage in MinIO

## Technology stack

- Frontend: Vue 3, TypeScript, Vite
- Backend: Python, FastAPI
- OCR: RapidOCR, Tesseract/PyTesseract
- Database: SQLite
- Object storage: MinIO or another S3-compatible service
- Document/image processing: PyMuPDF, Pillow, OpenCV

## Project structure

```text
DocuLens/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── schemas/
│   │   └── services/
│   ├── tests/
│   ├── .env.example
│   └── requirements.txt
├── frontend/
│   ├── src/
│   └── package.json
├── SETUP_WINDOWS.bat
├── START_WINDOWS.bat
└── README.md
```

## Windows installation

Requirements:

- Windows 10/11
- Python 3.10 or newer
- Node.js 20 or newer

From the project root:

1. Run `SETUP_WINDOWS.bat` once.
2. Copy `backend/.env.example` to `backend/.env` if setup did not create it.
3. Configure only the local values needed for your environment.
4. Run `START_WINDOWS.bat`.

The launcher starts the backend and frontend in separate terminal windows.

For manual startup:

```powershell
cd backend
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python -m uvicorn app.main:app --reload --port 8000
```

In another terminal:

```powershell
cd frontend
npm ci
npm run dev
```

If PowerShell blocks virtual-environment activation:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
```

## Local URLs

- Frontend: http://localhost:5173
- Backend API: http://127.0.0.1:8000
- API documentation: http://127.0.0.1:8000/docs

## Security

Do not commit `.env`, private keys, encryption keys, local databases, uploaded documents, or MinIO licenses. Use synthetic or anonymized documents for local demonstrations. Configure production secrets through a protected environment or secrets manager; the development key handling and local SQLite setup are not a production security architecture.

## Current project status

The project is usable for local document processing and review. OCR, field extraction, verification modules, SQLite persistence, the Vue interface, and the FastAPI API are implemented. MinIO result storage is implemented as an optional integration and should be verified against your deployed MinIO configuration before production use.
