@echo off
setlocal
chcp 65001 >nul
rem Désactive le démarrage automatique de HomeDesk. / Disables HomeDesk autostart.
set "LNK=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\HomeDesk.lnk"
if exist "%LNK%" (
  del "%LNK%"
  echo.
  echo   Démarrage automatique désactivé. / Autostart disabled.
) else (
  echo.
  echo   Le démarrage automatique n'était pas activé. / Autostart was not enabled.
)
echo.
pause
