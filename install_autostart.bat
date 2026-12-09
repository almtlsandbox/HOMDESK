@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
rem Active le démarrage automatique de HomeDesk à l'ouverture de session Windows.
rem Enables HomeDesk autostart at Windows sign-in.
set "TARGET=%~dp0start_homedesk.bat"
set "LNK=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\HomeDesk.lnk"
if not exist "%TARGET%" (
  echo start_homedesk.bat introuvable dans %~dp0
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:LNK); $s.TargetPath=$env:TARGET; $s.Arguments='--no-browser'; $s.WorkingDirectory=(Split-Path -Parent $env:TARGET); $s.WindowStyle=7; $s.IconLocation=$env:SystemRoot+'\System32\shell32.dll,15'; $s.Description='HomeDesk'; $s.Save()"
if errorlevel 1 (
  echo.
  echo   Impossible de créer le raccourci de démarrage. / Could not create the startup shortcut.
  pause
  exit /b 1
)
echo.
echo   Démarrage automatique activé.
echo   HomeDesk démarrera, fenêtre réduite, à chaque ouverture de session Windows.
echo   Autostart enabled: HomeDesk will start minimized at every Windows sign-in.
echo.
echo   Raccourci / Shortcut : %LNK%
echo   Pour l'annuler / To undo : uninstall_autostart.bat
echo.
choice /c ON /n /m "Lancer HomeDesk maintenant ? / Start HomeDesk now? [O/N] "
if errorlevel 2 exit /b 0
start "HomeDesk" /min "%TARGET%"
