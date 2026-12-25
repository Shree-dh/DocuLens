@echo off
setlocal
cd /d "%~dp0"

echo ==========================================
echo   DocuLens - First-time setup
echo ==========================================

where py >nul 2>nul
if errorlevel 1 (
  echo Python launcher "py" was not found. Install Python 3 and try again.
  pause
  exit /b 1
)
where node >nul 2>nul
if errorlevel 1 (
  echo Node.js was not found. Install Node.js 20+ and try again.
  pause
  exit /b 1
)
where npm >nul 2>nul
if errorlevel 1 (
  echo npm was not found. Reinstall Node.js with npm included.
  pause
  exit /b 1
)

if not exist "backend\.venv\Scripts\python.exe" (
  py -3 -m venv backend\.venv
  if errorlevel 1 goto :failed
)

echo.
echo Installing Python dependencies...
"backend\.venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto :failed
"backend\.venv\Scripts\python.exe" -m pip install -r backend\requirements.txt
if errorlevel 1 goto :failed

if not exist "backend\.env" (
  copy "backend\.env.example" "backend\.env" >nul
)

echo.
echo Installing frontend dependencies...
pushd frontend
call npm ci
if errorlevel 1 (
  popd
  goto :failed
)
popd

echo.
echo Setup completed successfully.
echo Next, run START_WINDOWS.bat
pause
exit /b 0

:failed
echo.
echo Setup failed. Read the error above, fix it, and run this file again.
pause
exit /b 1
