@echo off
rem Starts NoiraDEVIL Studio. The first time it gets its own small copy of Python from python.org.
setlocal
cd /d "%~dp0"
if exist "python\pythonw.exe" goto :run
if not "%~1"=="python" echo Preparing NoiraDEVIL Studio for the first time...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; [Net.ServicePointManager]::SecurityProtocol='Tls12'; $ProgressPreference='SilentlyContinue'; Invoke-WebRequest 'https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip' -OutFile 'python.zip'; Expand-Archive 'python.zip' 'python' -Force; Remove-Item 'python.zip'; if ((Get-AuthenticodeSignature 'python\pythonw.exe').Status -ne 'Valid') { Remove-Item 'python' -Recurse -Force; throw 'Python signature is not valid' }"
if not exist "python\pythonw.exe" (
  echo Could not get Python. Check the internet connection and try again.
  if not "%~1"=="python" pause
  exit /b 1
)
:run
if "%~1"=="python" exit /b 0
if exist "NoiraDEVIL Studio.exe" (
  start "" "NoiraDEVIL Studio.exe"
  exit /b 0
)
start "" "python\pythonw.exe" -X utf8 "%~dp0start.pyw"
