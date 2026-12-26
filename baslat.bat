@echo off
setlocal
chcp 65001 > nul
cd /d "%~dp0"

if not exist ".venv\Scripts\pythonw.exe" if not exist ".venv\Scripts\python.exe" (
    echo Kurulum henüz yapılmamış, otomatik kurulum başlatılıyor...
    call "%~dp0kurulum.bat" --no-pause
    if errorlevel 1 (
        exit /b 1
    )
)

if exist ".venv\Scripts\pythonw.exe" (
    start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0app_gui.py"
    exit /b 0
)

if exist ".venv\Scripts\python.exe" (
    start "" "%~dp0.venv\Scripts\python.exe" "%~dp0app_gui.py"
    exit /b 0
)

where pythonw > nul 2>&1
if not errorlevel 1 (
    start "" pythonw "%~dp0app_gui.py"
    exit /b 0
)

where python > nul 2>&1
if not errorlevel 1 (
    start "" python "%~dp0app_gui.py"
    exit /b 0
)

echo [HATA] Python yürütülebilir dosyası bulunamadı. Lütfen önce kurulum.bat dosyasını çalıştırın.
pause
exit /b 1
