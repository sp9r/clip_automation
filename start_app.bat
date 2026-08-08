@echo off
chcp 65001 > NUL
setlocal enabledelayedexpansion

echo ===================================================
echo   Clip Automation Unified Editor Service
echo ===================================================

cd /d "%~dp0"

if not exist ".\.venv\Scripts\python.exe" (
    echo [ERROR] .venv が見つかりません。セットアップを行ってください。
    pause
    exit /b 1
)

if not exist ".\editor_frontend\dist\index.html" (
    echo [INFO] editor_frontend/dist をビルドします...
    call npm --prefix editor_frontend run build
)

echo [INFO] ブラウザで Unified Editor (http://127.0.0.1:8766/) を開きます...
start http://127.0.0.1:8766/

echo [INFO] FastAPI Server を起動中 (port 8766)...
".\.venv\Scripts\python.exe" editor_api.py

pause
