@echo off
setlocal DisableDelayedExpansion
set "SCRIPT_DIR=%~dp0"
if exist "%SCRIPT_DIR%..\.venv\Scripts\python.exe" goto venv
if defined REBOT_PYTHON goto custom
py -3.13 -c "import sys; sys.exit(sys.version_info[:2] != (3, 13))" >nul 2>&1
if not errorlevel 1 goto py
python -c "import sys; sys.exit(sys.version_info[:2] != (3, 13))" >nul 2>&1
if not errorlevel 1 goto python
echo Python 3.13 is required. Install it from https://www.python.org/downloads/.
echo Or set REBOT_PYTHON to the full path of your Python 3.13 executable.
set "RESULT=1"
goto done
:venv
"%SCRIPT_DIR%..\.venv\Scripts\python.exe" "%SCRIPT_DIR%manage.py" %*
set "RESULT=%ERRORLEVEL%"
goto done
:custom
"%REBOT_PYTHON%" "%SCRIPT_DIR%manage.py" %*
set "RESULT=%ERRORLEVEL%"
goto done
:py
py -3.13 "%SCRIPT_DIR%manage.py" %*
set "RESULT=%ERRORLEVEL%"
goto done
:python
python "%SCRIPT_DIR%manage.py" %*
set "RESULT=%ERRORLEVEL%"
:done
if not "%REBOT_NO_PAUSE%"=="1" pause
exit /b %RESULT%
