@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [エラー] .venv が見つかりません。
    echo README.md の「初回セットアップ」を実行してください。
    pause
    exit /b 1
)

where ffmpeg >nul 2>nul
if errorlevel 1 (
    echo [警告] ffmpeg が PATH に見つかりません。
)

where ffprobe >nul 2>nul
if errorlevel 1 (
    echo [警告] ffprobe が PATH に見つかりません。
)

echo YouTube Clip Automation を起動します。
echo ブラウザで http://127.0.0.1:7860 を開いてください。
echo 終了時は、処理を安全に停止してから Ctrl+C を押してください。
echo.

".venv\Scripts\python.exe" "ui\app.py"
set "APP_EXIT_CODE=%ERRORLEVEL%"

echo.
echo アプリを終了しました。終了コード: %APP_EXIT_CODE%
pause
exit /b %APP_EXIT_CODE%
