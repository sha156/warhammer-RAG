@echo off
setlocal
chcp 65001 >nul
REM Scheduled task wh40k-oracle-update creates a fresh UTC-stamped evidence folder.
cd /d "%~dp0.." || exit /b 1

set "HTTP_PROXY=http://127.0.0.1:7890"
set "HTTPS_PROXY=http://127.0.0.1:7890"

echo ================================================================ >> db_update.log
echo [%DATE% %TIME%] db_compile update --stage-only start >> db_update.log
.venv\Scripts\python.exe -m db_compile update --stage-only >> db_update.log 2>&1
set "UPDATE_EXIT=%ERRORLEVEL%"
echo [%DATE% %TIME%] db_compile update --stage-only exit code %UPDATE_EXIT% >> db_update.log
exit /b %UPDATE_EXIT%
