@echo off
setlocal EnableExtensions
cd /d "%~dp0\.."
if not exist release\RVGLTelemetry.exe (
    echo ERROR: Build the EXE first with scripts\BUILD_WINDOWS_RELEASE.bat
    pause
    exit /b 1
)
if not exist release\config.ini (
    echo ERROR: release\config.ini is missing.
    pause
    exit /b 1
)
if not exist release\README.txt (
    echo ERROR: release\README.txt is missing.
    pause
    exit /b 1
)
if exist RVGL-Telemetry-v1.0.3-Windows.zip del /q RVGL-Telemetry-v1.0.3-Windows.zip
powershell -NoProfile -ExecutionPolicy Bypass -Command "Compress-Archive -Path 'release\*' -DestinationPath 'RVGL-Telemetry-v1.0.3-Windows.zip' -Force"
if errorlevel 1 (
    echo ERROR: Could not create the ZIP.
    pause
    exit /b 1
)
echo.
echo Public ZIP created:
echo %CD%\RVGL-Telemetry-v1.0.3-Windows.zip
echo.
pause
