@echo off
rem Tally mit Doppelklick starten (Windows). Nur ASCII-Zeichen, damit jede Konsole den Text richtig zeigt.
setlocal
cd /d "%~dp0"
title Tally
echo.
echo   Tally wird gestartet. Dieses Fenster bitte offen lassen.
echo   Zum Beenden: dieses Fenster schliessen.
echo.

where uv >nul 2>nul
if errorlevel 1 (
  echo   Das Programm "uv" fehlt. Es richtet Python und alles Weitere ein.
  echo   Einmal installieren: https://docs.astral.sh/uv/  ^(dort "Installation"^)
  echo   Danach diese Datei erneut doppelt anklicken.
  echo.
  pause
  exit /b 1
)

echo   Schritt 1 von 3: Umgebung einrichten ^(beim ersten Mal mit Internet, danach ohne^) ...
uv sync --locked --offline >nul 2>nul
if errorlevel 1 uv sync --locked
if errorlevel 1 (
  echo.
  echo   Die Umgebung konnte nicht eingerichtet werden. Beim ersten Start wird Internet gebraucht.
  echo.
  pause
  exit /b 1
)

echo   Schritt 2 von 3: Sprachmodell suchen ...
set "TALLY_MODUS="
where ollama >nul 2>nul
if errorlevel 1 (
  echo   Ollama ist nicht installiert. Tally startet mit gespeicherten Antworten:
  echo   Es gehen dann nur die aufgezeichneten Saetze, zum Beispiel
  echo   "Halle 2 bis heute Abend leer raeumen".
  set "TALLY_MODUS=--wiedergabe"
  goto :start
)
curl -s -m 3 http://127.0.0.1:11434/api/version >nul 2>nul
if errorlevel 1 (
  echo   Ollama laeuft noch nicht und wird gestartet ...
  start "Ollama" /min ollama serve
  timeout /t 4 /nobreak >nul
)

:start
echo   Schritt 3 von 3: Leitstand starten. Der Browser oeffnet sich gleich von selbst.
echo   Falls nicht: http://127.0.0.1:8765 im Browser eingeben.
echo.
uv run --locked --offline tally serve --oeffnen %TALLY_MODUS%
echo.
echo   Tally wurde beendet.
pause
