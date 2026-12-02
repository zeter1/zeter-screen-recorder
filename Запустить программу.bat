@echo off
setlocal
cd /d "%~dp0"
where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw "ZeTer Screen Recorder.py"
) else (
    python "ZeTer Screen Recorder.py"
)
endlocal
