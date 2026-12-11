@echo off
cd /d "%~dp0"
python "%~dp0publicar_instagram.py"
if errorlevel 1 pause
