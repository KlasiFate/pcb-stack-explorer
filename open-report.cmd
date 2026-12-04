@echo off
setlocal
set "LOWLOSS_REPORT_PATH=%~dp0lowloss-results\review.html"
if exist "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" (
  start "" "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" "%LOWLOSS_REPORT_PATH%"
  exit /b
)
if exist "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe" (
  start "" "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe" "%LOWLOSS_REPORT_PATH%"
  exit /b
)
start "" "%LOWLOSS_REPORT_PATH%"
