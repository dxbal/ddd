@echo off
cd /d "%~dp0"

set PY=py
where py >nul 2>nul
if errorlevel 1 set PY=python

%PY% --version
if errorlevel 1 goto sempython

rem instala so o que estiver faltando
%PY% -c "import pygame" >nul 2>nul
if errorlevel 1 %PY% -m pip install pygame-ce
%PY% -c "import websocket; websocket.create_connection" >nul 2>nul
if errorlevel 1 %PY% -m pip install websocket-client

%PY% main.py
if errorlevel 1 pause
exit /b

:sempython
echo.
echo Python nao encontrado. Instale em https://www.python.org/downloads/
echo e depois abra este arquivo de novo.
pause
