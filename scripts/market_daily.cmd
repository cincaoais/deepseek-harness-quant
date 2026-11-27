@echo off
REM Daily US / Bursa Malaysia run: update data, build decision cards, sync moomoo orders and fills
REM (skipped in preview mode), print holdings and exit alerts, then ask the AI personas (skipped when
REM no LLM key is set). Orders are only sent from /pitch.  Usage: market_daily.cmd US
cd /d "%~dp0.."
REM output redirected to a log file is cp1252 otherwise, which cannot encode the arrows the scripts print
set PYTHONIOENCODING=utf-8
set MARKET=%1
if "%MARKET%"=="" set MARKET=US
set PY=python
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
REM --bars is required: any other step flag (here --macro) turns the default bar update off
%PY% data\market_update.py --market %MARKET% --universe all --stocks-only --bars --macro || exit /b 1
%PY% strategy\market_pitch.py --market %MARKET%
%PY% strategy\market_orders.py --market %MARKET% --sync
%PY% strategy\market_positions.py --market %MARKET%
%PY% strategy\market_personas.py --market %MARKET% --consult
