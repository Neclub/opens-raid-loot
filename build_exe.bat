@echo off
setlocal EnableExtensions
cd /d "%~dp0"

echo ========================================
echo  Opens Raid Loot - Build app + installer
echo  (lean Qt bundle — full app features)
echo ========================================
echo.

where py >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python launcher "py" was not found.
    echo Install Python 3 and try again.
    pause
    exit /b 1
)

if not exist "OpensRaidLoot.spec" (
    echo ERROR: OpensRaidLoot.spec is missing.
    pause
    exit /b 1
)

set "ISCC="
for %%P in (
    "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
    "%ProgramFiles%\Inno Setup 6\ISCC.exe"
    "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
) do if not defined ISCC if exist "%%~P" set "ISCC=%%~P"
if not defined ISCC (
    echo ERROR: Inno Setup 6 was not found.
    echo Install it with:  winget install JRSoftware.InnoSetup
    pause
    exit /b 1
)

for /f "usebackq delims=" %%V in (`py -3 -c "import app; print(app.__version__)"`) do set "APP_VERSION=%%V"
if not defined APP_VERSION (
    echo ERROR: Could not read the version from app\__init__.py.
    pause
    exit /b 1
)
echo Version: %APP_VERSION%
echo.

echo [1/5] Installing app dependencies and PyInstaller...
py -3 -m pip install -r requirements.txt pyinstaller -q
if errorlevel 1 (
    echo ERROR: pip install failed.
    pause
    exit /b 1
)

echo [2/5] Cleaning previous build output...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

echo [3/5] Packaging the app folder (this can take a few minutes)...
REM The app folder goes under build\ (scratch space); dist\ gets only the installer.
py -3 -m PyInstaller --noconfirm --clean --distpath build\app --workpath build\work OpensRaidLoot.spec
if errorlevel 1 (
    echo.
    echo ERROR: PyInstaller failed.
    pause
    exit /b 1
)

echo [4/5] Building the installer with Inno Setup...
"%ISCC%" /Q /DMyAppVersion=%APP_VERSION% "installer\OpensRaidLoot.iss"
if errorlevel 1 (
    echo.
    echo ERROR: Inno Setup failed.
    pause
    exit /b 1
)

echo [5/5] Done.
echo.
echo Installer: %cd%\dist\OpensRaidLoot-Setup-%APP_VERSION%.exe
echo.
echo To publish: create a GitHub release tagged v%APP_VERSION% and attach that installer.
echo Installed copies check GitHub on startup and offer the update.
echo.
if not "%~1"=="--no-pause" pause
endlocal
