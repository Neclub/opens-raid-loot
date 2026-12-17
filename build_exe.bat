@echo off
setlocal EnableExtensions
cd /d "%~dp0"

echo ========================================
echo  Opens Raid Loot - Build single .exe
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

echo [1/4] Installing app dependencies and PyInstaller...
py -3 -m pip install -r requirements.txt pyinstaller -q
if errorlevel 1 (
    echo ERROR: pip install failed.
    pause
    exit /b 1
)

echo [2/4] Cleaning previous build output...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

echo [3/4] Packaging lean one-file executable (this can take a few minutes)...
py -3 -m PyInstaller --noconfirm --clean OpensRaidLoot.spec
if errorlevel 1 (
    echo.
    echo ERROR: PyInstaller failed.
    pause
    exit /b 1
)

echo [4/4] Done.
echo.
for %%A in ("dist\OpensRaidLoot.exe") do echo Executable: %cd%\dist\OpensRaidLoot.exe  (%%~zA bytes)
echo.
echo config.json will be created next to the .exe when you save settings.
echo.
pause
endlocal
