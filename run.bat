@echo off
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" goto :have_env

echo [ClipForge] Menyiapkan environment Python...
py -3.12 -m venv .venv 2>nul
if exist ".venv\Scripts\python.exe" goto :install

echo [ClipForge] Python 3.12 tidak ada, mencoba python default...
python -m venv .venv
if not exist ".venv\Scripts\python.exe" goto :no_python

:install
echo [ClipForge] Install dependency (sekali saja)...
.venv\Scripts\python.exe -m pip install -q -U pip
if exist "requirements.lock.txt" (
  .venv\Scripts\python.exe -m pip install -q -r requirements.lock.txt
) else (
  .venv\Scripts\python.exe -m pip install -q -r requirements.txt
)
if errorlevel 1 goto :err

:have_env
where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo.
  echo [PERINGATAN] ffmpeg tidak ada di PATH.
  echo Install dulu:  winget install Gyan.FFmpeg
  echo lalu buka ulang run.bat.
  echo.
  pause
)

echo [ClipForge] http://127.0.0.1:7860
start "" http://127.0.0.1:7860
.venv\Scripts\python.exe main.py
goto :eof

:no_python
echo [ClipForge] Python tidak ditemukan. Install Python 3.12 dari python.org
pause
goto :eof

:err
echo [ClipForge] Instalasi dependency gagal. Cek pesan di atas.
pause
