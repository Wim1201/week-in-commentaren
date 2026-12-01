@echo off
rem ============================================================================
rem  De week in commentaren - wekelijkse run (Windows Taakplanner, zondag 06:30)
rem
rem  1. start Chrome als die nog niet draait (Claude in Chrome heeft Chrome nodig)
rem  2. zet de weekopdracht klaar (scripts\weekinfo.py -> logs\opdracht.md)
rem  3. laat Claude de aflevering maken:  claude --chrome -p  < logs\opdracht.md
rem     (Claude voert zelf geen git uit)
rem  4. controleert het resultaat (scripts\check_episode.py)
rem  5. commit episodes\<datum>.md en shownotes\<datum>.md en pusht naar main.
rem     Alleen vanaf de branch main; anders staat er "NIET OP MAIN" in het logboek.
rem     GitHub (publish.yml) maakt daarna de audio, zet de aflevering in de app en
rem     stuurt een melding via ntfy. Op deze pc wordt geen mp3 meer gemaakt.
rem
rem  Logboek: logs\taakplanner.log (kort) en logs\claude-<datum>.log (volledig)
rem  Melding als de run op de pc mislukt: ntfy-onderwerp in het bestand .ntfy_topic
rem ============================================================================
setlocal EnableDelayedExpansion
cd /d "%~dp0.."
rem Uitvoer van Python als UTF-8, zodat tekens als e-trema goed in het logboek komen.
set PYTHONIOENCODING=utf-8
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

rem --- 2. weekopdracht --------------------------------------------------------
for /f "tokens=1,2" %%a in ('python scripts\weekinfo.py') do (set MODE=%%a& set EPID=%%b)
if not defined MODE (
  set REASON=weekinfo.py gaf geen uitvoer
  goto fail
)
echo %date% %time%  modus !MODE!, aflevering !EPID!>>%LOG%

rem --- 3. Claude --------------------------------------------------------------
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
)

rem --- 4. controleren ---------------------------------------------------------
rem Ook in de modus CONTROLE: staat de aflevering nog niet op GitHub, dan gaat hij nu mee.
python scripts\check_episode.py !EPID! >>%LOG% 2>&1
if errorlevel 1 (
  set REASON=de aflevering haalt de controle niet
  goto fail
)

rem --- 5. committen en pushen naar main ---------------------------------------
set BRANCH=
for /f %%b in ('git rev-parse --abbrev-ref HEAD 2^>nul') do set BRANCH=%%b
if /i not "!BRANCH!"=="main" (
  echo %date% %time%  NIET OP MAIN, branch is "!BRANCH!": niets gepusht>>%LOG%
  set REASON=NIET OP MAIN: de map staat op branch !BRANCH!, de aflevering is niet gepusht
  goto fail
)

rem Alleen de aflevering en de shownotes van deze week; andere wijzigingen blijven staan.
git add -- "episodes/!EPID!.md" "shownotes/!EPID!.md" >>%LOG% 2>&1
git diff --cached --quiet -- "episodes/!EPID!.md" "shownotes/!EPID!.md"
if errorlevel 1 (
  git commit -q -m "Aflevering !EPID! via pc" -- "episodes/!EPID!.md" "shownotes/!EPID!.md" >>%LOG% 2>&1
  if errorlevel 1 (
    set REASON=git commit van de aflevering mislukt
    goto fail
  )
  echo %date% %time%  aflevering !EPID! gecommit>>%LOG%
)

git fetch -q origin main >>%LOG% 2>&1
set AHEAD=0
for /f %%n in ('git rev-list --count origin/main..HEAD 2^>nul') do set AHEAD=%%n
if "!AHEAD!"=="0" (
  echo %date% %time%  GESLAAGD: niets te pushen, aflevering !EPID! staat al op GitHub>>%LOG%
  exit /b 0
)

rem Pushen, maximaal drie pogingen
for /l %%i in (1,1,3) do (
  git pull -q --rebase --autostash origin main >>%LOG% 2>&1
  git push -q origin main >>%LOG% 2>&1 && goto pushed
  timeout /t 20 /nobreak >nul
)
set REASON=PUSH MISLUKT: aflevering !EPID! staat niet op GitHub
goto fail

:pushed
echo %date% %time%  GESLAAGD: aflevering !EPID! gepusht; GitHub maakt de audio en zet hem in de app>>%LOG%
exit /b 0

:fail
echo %date% %time%  MISLUKT: !REASON!>>%LOG%
if exist .ntfy_topic (
  set /p TOPIC=<.ntfy_topic
  curl -s -H "Title: De week in commentaren: run mislukt" -H "Tags: warning" -d "!REASON! (zie logs\taakplanner.log)" "https://ntfy.sh/!TOPIC!" >nul
)
exit /b 1
