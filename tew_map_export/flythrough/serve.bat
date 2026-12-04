@echo off
rem Serves this folder at http://localhost:8010 (this PC only) and opens the fly-through.
rem Uses the py launcher if present, otherwise python on PATH.
cd /d "%~dp0"
set PORT=8010
start "" cmd /c "timeout /t 2 >nul & start "" http://localhost:%PORT%/"
where py >nul 2>nul && (py -m http.server %PORT% --bind 127.0.0.1) || (python -m http.server %PORT% --bind 127.0.0.1)
