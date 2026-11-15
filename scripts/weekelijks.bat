@echo off
rem ============================================================================
rem  De week in commentaren - wekelijkse run (Windows Taakplanner, zondag 06:30)
rem
rem  1. start Chrome als die nog niet draait (Claude in Chrome heeft Chrome nodig)
rem  2. haalt de laatste versie van GitHub op
rem  3. zet de weekopdracht klaar (scripts\weekinfo.py -> logs\opdracht.md)
rem  4. laat Claude de aflevering maken:  claude --chrome -p  < logs\opdracht.md
rem  5. controleert het resultaat (scripts\check_episode.py) en commit + pusht
rem     episodes\ en shownotes\; GitHub maakt daarna de mp3 en publiceert
rem
rem  Logboek: logs\taakplanner.log (kort) en logs\claude-<datum>.log (volledig)
rem  Melding bij een fout: zet je ntfy-onderwerp in het bestand .ntfy_topic
rem ============================================================================
setlocal EnableDelayedExpansion
cd /d "%~dp0.."
if not exist logs mkdir logs
set LOG=logs\taakplanner.log
for /f %%d in ('powershell -NoProfile -Command "Get-Date -Format yyyy-MM-dd_HHmm"') do set STAMP=%%d
set CLOG=logs\claude-%STAMP%.log
echo.>>%LOG%
echo %date% %time%  start>>%LOG%

rem --- 1. Chrome --------------------------------------------------------------
tasklist /FI "IMAGENAME eq chrome.exe" 2>nul | find /i "chrome.exe" >nul
if errorlevel 1 (
  echo %date% %time%  Chrome gestart>>%LOG%
  if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" (
    start "" "%ProgramFiles%\Google\Chrome\Application\chrome.exe"
  ) else (
    start "" "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
  )
  timeout /t 25 /nobreak >nul
)

rem --- 2. laatste versie ------------------------------------------------------
git pull -q --rebase --autostash origin main >>%LOG% 2>&1

rem --- 3. weekopdracht --------------------------------------------------------
for /f "tokens=1,2" %%a in ('python scripts\weekinfo.py') do (set MODE=%%a& set EPID=%%b)
if not defined MODE (
  set REASON=weekinfo.py gaf geen uitvoer
  goto fail
)
echo %date% %time%  modus !MODE!, aflevering !EPID!>>%LOG%

rem --- 4. Claude --------------------------------------------------------------
del /q logs\laatste_run.txt 2>nul
call "%APPDATA%\npm\claude.cmd" --chrome -p --permission-mode acceptEdits ^
  --allowedTools "mcp__claude-in-chrome" "Read" "Write" "Edit" "Glob" "Grep" "Bash(python scripts/check_episode.py:*)" "Bash(python scripts\check_episode.py:*)" ^
  < logs\opdracht.md > %CLOG% 2>&1
set CL_EXIT=%errorlevel%
echo %date% %time%  claude klaar (exitcode %CL_EXIT%), zie %CLOG%>>%LOG%
if not "%CL_EXIT%"=="0" (
  set REASON=Claude stopte met exitcode %CL_EXIT%
  goto fail
)

if /i "!MODE!"=="CONTROLE" (
  findstr /i /c:"CONTROLE" logs\laatste_run.txt >nul 2>&1 || (set REASON=Claude schreef geen controleverslag& goto fail)
  echo %date% %time%  CONTROLE GESLAAGD: aflevering bestond al, Chrome en Claude werken>>%LOG%
  type logs\laatste_run.txt>>%LOG%
  exit /b 0
)

rem --- 5. controleren, committen, pushen -------------------------------------
python scripts\check_episode.py !EPID! >>%LOG% 2>&1
if errorlevel 1 (
  set REASON=de aflevering haalt de controle niet
  goto fail
)
git add -- "episodes/!EPID!.md" "shownotes/!EPID!.md" >>%LOG% 2>&1
git commit -q -m "Aflevering !EPID! (weekelijkse run)" >>%LOG% 2>&1
for /l %%i in (1,1,3) do (
  git pull -q --rebase --autostash origin main >>%LOG% 2>&1
  git push -q origin main >>%LOG% 2>&1 && goto pushed
  timeout /t 20 /nobreak >nul
)
set REASON=push naar GitHub mislukt
goto fail

:pushed
echo %date% %time%  GESLAAGD: aflevering !EPID! gepusht; GitHub maakt nu de mp3>>%LOG%
exit /b 0

:fail
echo %date% %time%  MISLUKT: !REASON!>>%LOG%
if exist .ntfy_topic (
  set /p TOPIC=<.ntfy_topic
  curl -s -H "Title: De week in commentaren: run mislukt" -H "Tags: warning" -d "!REASON! (zie logs\taakplanner.log)" "https://ntfy.sh/!TOPIC!" >nul
)
exit /b 1
