@echo off
chcp 65001 >nul
setlocal EnableExtensions DisableDelayedExpansion
title FurCast Breed Predictor

set "REPO=%~dp0"
set "MODEL=%BREED_MODEL_PATH%"
if not defined MODEL set "MODEL=%REPO%breed_identification\artifacts\oxford_b3_v1\best_model.pth"
set "PYTHON=%BREED_PYTHON%"
if not defined PYTHON if exist "%REPO%breed_identification\.venv\Scripts\python.exe" set "PYTHON=%REPO%breed_identification\.venv\Scripts\python.exe"
if not defined PYTHON if exist "%REPO%.venv\Scripts\python.exe" set "PYTHON=%REPO%.venv\Scripts\python.exe"
if not defined PYTHON if exist "%REPO%..\.venv\Scripts\python.exe" set "PYTHON=%REPO%..\.venv\Scripts\python.exe"
if not defined PYTHON if exist "%REPO%..\..\.venv\Scripts\python.exe" set "PYTHON=%REPO%..\..\.venv\Scripts\python.exe"
if not defined PYTHON set "PYTHON=python"

echo FurCast Oxford EfficientNet-B3 breed predictor
echo.
if not "%~1"=="" (
    set "IMAGE=%~1"
) else (
    echo Paste or drag one JPG/PNG photo into this window, then press Enter.
    set /p "IMAGE=Image path: "
)
set "IMAGE=%IMAGE:"=%"

if not defined IMAGE (
    echo ERROR: No image path was provided.
    goto finish
)
if not exist "%IMAGE%" (
    echo ERROR: Image file not found: "%IMAGE%"
    goto finish
)
if not exist "%MODEL%" (
    echo ERROR: Model not found: %MODEL%
    echo Set BREED_MODEL_PATH to the downloaded best_model.pth if needed.
    goto finish
)

pushd "%REPO%"
"%PYTHON%" -m breed_identification.predict --image "%IMAGE%" --checkpoint "%MODEL%"
set "RESULT=%ERRORLEVEL%"
popd
if not "%RESULT%"=="0" echo Prediction failed with code %RESULT%.

:finish
echo.
pause
endlocal
