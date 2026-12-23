@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "PYLAUNCHER_ALLOW_INSTALL="
set "PYTHON_MANAGER_AUTOMATIC_INSTALL=false"
set "PYEXE="
if not exist "%~dp0main.py" (
  echo Cannot find main.py. Extract the complete LebotBench ZIP before starting.
  goto failed
)
rem Only try existing Python executables. Skip Microsoft Store shortcuts.
for %%V in (312 3) do (
  set "TARGET=%%V"
  call :find_python
  if defined PYEXE goto run
)
echo CPython 3.12 or newer is required. Recommended version is 3.12.10.
echo Install it from https://www.python.org/downloads/ and add Python to PATH.
goto failed

:find_python
if "%TARGET%"=="312" (
  set "CHECK=sys.version_info[:2] == (3,12)"
  set "UVVER=3.12"
  set "PYTAG=3.12"
) else (
  set "CHECK=sys.version_info >= (3,12)"
  set "UVVER=>=3.12"
  set "PYTAG=3"
)
for /f "delims=" %%P in ('where.exe python3.12.exe python.exe python3.exe 2^>nul ^| findstr.exe /i /v /c:"\WindowsApps"') do (
  "%%P" -I -B -S -c "import sys; sys.exit(not (sys.implementation.name == 'cpython' and %CHECK%))" >nul 2>&1
  if not errorlevel 1 (
    set "PYEXE=%%P"
    exit /b 0
  )
)
rem Query installed versions before using a Python launcher selector.
py -0p 2>nul | findstr.exe /l /c:"%PYTAG%." /c:"-%PYTAG% " /c:":%PYTAG% " >nul
if not errorlevel 1 (
  for /f "delims=" %%P in ('py -%PYTAG% -I -B -S -c "import sys; print(sys.executable)" 2^>nul') do (
    "%%P" -I -B -S -c "import sys; sys.exit(not (sys.implementation.name == 'cpython' and %CHECK%))" >nul 2>&1
    if not errorlevel 1 (
      set "PYEXE=%%P"
      exit /b 0
    )
  )
)
for /f "delims=" %%P in ('uv python find --offline --no-python-downloads --no-config --no-project "cpython@%UVVER%" 2^>nul') do if exist "%%P" set "PYEXE=%%P"
exit /b 0

:run
"%PYEXE%" -B -X utf8 "%~dp0main.py" %*
set "RC=%ERRORLEVEL%"
goto finish
:failed
set "RC=1"
:finish
if "%~1"=="" pause
exit /b %RC%
