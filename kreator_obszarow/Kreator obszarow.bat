@echo off
rem Kreator obszarow (samodzielny): kreator.exe, a bez exe - Python
if exist "%~dp0..\kreator.exe" (
  start "" "%~dp0..\kreator.exe"
) else (
  start "" pythonw "%~dp0..\kreator.py"
)
