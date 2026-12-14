@echo off
setlocal EnableExtensions
cd /d "%~dp0\.."

echo ================================================
echo RVGL Telemetry v1.0.3 - Windows Release Build
echo ================================================
echo.

echo [1/4] Finding Python...
set "PYTHON_EXE="
where python >nul 2>nul
if not errorlevel 1 (
    python -c "import sys; sys.exit(0)" >nul 2>nul
    if not errorlevel 1 set "PYTHON_EXE=python"
)
if not defined PYTHON_EXE (
    where py >nul 2>nul
    if not errorlevel 1 (
        py -3 -c "import sys; sys.exit(0)" >nul 2>nul
        if not errorlevel 1 set "PYTHON_EXE=py -3"
    )
)
if not defined PYTHON_EXE (
    echo ERROR: A working Python 3 installation was not found.
    echo Install Python 3.11-3.13 and make sure python.exe is on PATH.
    pause
    exit /b 1
)

%PYTHON_EXE% --version
if errorlevel 1 (
    echo ERROR: Python could not be started.
    pause
    exit /b 1
)

echo.
echo [2/4] Checking build packages...
%PYTHON_EXE% -m pip --version >nul 2>nul
if errorlevel 1 (
    echo pip is missing. Trying ensurepip...
    %PYTHON_EXE% -m ensurepip --upgrade
    if errorlevel 1 (
        echo ERROR: Could not enable pip.
        pause
        exit /b 1
    )
)
%PYTHON_EXE% -m pip install --upgrade -r requirements.txt
if errorlevel 1 (
    echo ERROR: Failed to install build packages.
    pause
    exit /b 1
)

if not exist src\RVGLTelemetry.py (
    echo ERROR: src\RVGLTelemetry.py is missing.
    pause
    exit /b 1
)

if not exist assets\RVGLTelemetry.ico (
    echo ERROR: assets\RVGLTelemetry.ico is missing.
    pause
    exit /b 1
)

if not exist version_info.txt (
    echo ERROR: version_info.txt is missing.
    pause
    exit /b 1
)

if not exist RVGLTelemetry.spec (
    echo ERROR: RVGLTelemetry.spec is missing.
    pause
    exit /b 1
)

if not exist config.ini (
    echo ERROR: config.ini is missing.
    pause
    exit /b 1
)

if not exist docs\README.txt (
    echo ERROR: docs\README.txt is missing.
    pause
    exit /b 1
)

echo.
echo [3/4] Building the no-console EXE...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

%PYTHON_EXE% -m PyInstaller --noconfirm --clean RVGLTelemetry.spec
if errorlevel 1 (
    echo ERROR: PyInstaller build failed.
    pause
    exit /b 1
)

if not exist dist\RVGLTelemetry.exe (
    echo ERROR: RVGLTelemetry.exe was not created.
    pause
    exit /b 1
)

echo.
echo [4/4] Preparing the player release folder...
if exist release rmdir /s /q release
mkdir release
copy /y dist\RVGLTelemetry.exe release\RVGLTelemetry.exe >nul
copy /y config.ini release\config.ini >nul
copy /y docs\README.txt release\README.txt >nul

echo.
echo ================================================
echo BUILD COMPLETE
echo ================================================
echo Player files are in:
echo %CD%\release\
echo.
echo The release folder should contain only:
echo   RVGLTelemetry.exe
echo   config.ini
echo   README.txt
echo.
pause
