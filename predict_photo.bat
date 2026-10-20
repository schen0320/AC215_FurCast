@echo off
if "%~1"=="" (
    call "%~dp0run_breed_predictor.cmd"
) else (
    call "%~dp0run_breed_predictor.cmd" "%~1"
)
