@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
set "REPO=%~dp0"
set "PYTHON=%BREED_PYTHON%"
if not defined PYTHON if exist "%REPO%breed_identification\.venv\Scripts\python.exe" set "PYTHON=%REPO%breed_identification\.venv\Scripts\python.exe"
if not defined PYTHON if exist "%REPO%.venv\Scripts\python.exe" set "PYTHON=%REPO%.venv\Scripts\python.exe"
if not defined PYTHON if exist "%REPO%..\.venv\Scripts\python.exe" set "PYTHON=%REPO%..\.venv\Scripts\python.exe"
if not defined PYTHON if exist "%REPO%..\..\.venv\Scripts\python.exe" set "PYTHON=%REPO%..\..\.venv\Scripts\python.exe"
if not defined PYTHON set "PYTHON=python"
echo Keep this window open. Once startup completes, open http://127.0.0.1:8000
echo Upload a JPG/PNG photo in the page. Ctrl+C stops the local service.
pushd "%REPO%"
"%PYTHON%" -m uvicorn breed_identification.api:app --host 127.0.0.1 --port 8000
popd
pause
endlocal
