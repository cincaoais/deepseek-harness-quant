@echo off
REM DeepSeek API key setup: replaces DEEPSEEK_API_KEY in harness\home\.credentials.yaml, keeps the other keys
cd /d "%~dp0"
set PY=python
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
%PY% scripts\setup_api.py
