@echo off
rem STEM entry point. Run from the tew_texture_import folder: .\stem doctor
rem Load env.ps1 first (it sets TEW_LIVE_GAME and TEW_STEM).
"%~dp0.venv\Scripts\python.exe" "%~dp0scripts\stem.py" %*
