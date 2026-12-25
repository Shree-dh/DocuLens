@echo off
setlocal
cd /d "%~dp0"

if not exist "backend\.venv\Scripts\python.exe" (
  echo Run SETUP_WINDOWS.bat first.
  pause
  exit /b 1
)
if not exist "frontend\node_modules\.bin\vite.cmd" (
  echo Frontend dependencies are missing. Run SETUP_WINDOWS.bat first.
  pause
  exit /b 1
)
if not exist "backend\.env" (
  copy "backend\.env.example" "backend\.env" >nul
)

start "DocuLens API" powershell -NoExit -ExecutionPolicy Bypass -Command "Set-Location -LiteralPath '%CD%\backend'; & '.\.venv\Scripts\Activate.ps1'; python -m uvicorn app.main:app --reload --port 8000"
start "DocuLens Frontend" powershell -NoExit -ExecutionPolicy Bypass -Command "Set-Location -LiteralPath '%CD%\frontend'; npm run dev"

echo.
echo DocuLens is starting in two terminal windows.
echo Frontend: http://localhost:5173
echo API docs: http://127.0.0.1:8000/docs
echo.
