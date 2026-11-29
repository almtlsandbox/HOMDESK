@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
echo.
echo   HomeDesk
echo.
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
%PY% --version >nul 2>nul || (
  echo Python 3.10 ou plus recent est requis : https://www.python.org/downloads/
  echo Cochez "Add python.exe to PATH" pendant l'installation.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo Creation de l'environnement Python...
  %PY% -m venv .venv || (pause & exit /b 1)
)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt || (
  echo Installation des dependances impossible. Verifiez la connexion Internet.
  pause
  exit /b 1
)
if not exist config.json copy config.example.json config.json >nul
".venv\Scripts\python.exe" -m homedesk %*
pause
