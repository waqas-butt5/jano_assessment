@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"
if /i "%~1"=="__ai" goto :run_ai
if /i "%~1"=="__node" goto :run_node
if /i "%~1"=="__supervisor" goto :supervisor

if not exist .ai-data mkdir .ai-data
if not exist booth.env (
  copy /y booth.env.example booth.env >nul
  echo Created booth.env from booth.env.example
)
if not exist node_modules (
  call npm install
)
call npm run build

set APP_PORT=3000
for /f "usebackq tokens=1,* delims==" %%a in (`findstr /b "APP_PORT=" booth.env`) do set APP_PORT=%%b

set "EXIT_CODE=0"
set "BOOTH_DIR=%CD%"
set "BOOTH_LASTPID=%CD%\.ai-data\worker-self.pid"
call :record_worker_pid
if errorlevel 1 (
  echo Could not record this script process id.
  set EXIT_CODE=1
  goto cleanup
)

set "BOOTH_PIDFILE=%CD%\.ai-data\booth-pids-!WORKER_PID!.txt"
set "BOOTH_LASTPID=%CD%\.ai-data\last-child-!WORKER_PID!.pid"
set "BOOTH_REQUEST=%CD%\.ai-data\launch-request-!WORKER_PID!.txt"
set "BOOTH_LAUNCHING=%CD%\.ai-data\launching-!WORKER_PID!.txt"
del /f /q "%BOOTH_PIDFILE%" "%BOOTH_LASTPID%" "%BOOTH_REQUEST%" "%BOOTH_LAUNCHING%" >nul 2>&1

call :start_supervisor
if errorlevel 1 (
  echo Could not arm Ctrl+C cleanup.
  set EXIT_CODE=1
  goto cleanup
)

set "BOOTH_CMD=/d /c start.cmd __ai"
call :request_launch
if errorlevel 1 (
  echo Could not record the AI process id.
  set EXIT_CODE=1
  goto cleanup
)
set "AI_PID=!LAUNCH_PID!"

set ready=0
for /l %%i in (1,1,240) do (
  findstr /c:READY .ai-data\run_ai.log >nul 2>&1 && set ready=1 && goto ai_ready
  call :pid_alive !AI_PID!
  if errorlevel 1 (
    echo The AI service stopped while starting. See apps/booth/.ai-data/run_ai.log
    set EXIT_CODE=1
    goto cleanup
  )
  ping -n 2 127.0.0.1 >nul
)
:ai_ready
if !ready! neq 1 (
  echo The AI service did not become ready.
  set EXIT_CODE=1
  goto cleanup
)

set "BOOTH_CMD=/d /c start.cmd __node %APP_PORT%"
call :request_launch
if errorlevel 1 (
  echo Could not record the Node process id.
  set EXIT_CODE=1
  goto cleanup
)
set "NODE_PID=!LAUNCH_PID!"

ping -n 2 127.0.0.1 >nul
set "URL=http://127.0.0.1:%APP_PORT%"
start "" chrome %URL%

:wait_node
call :pid_alive !NODE_PID!
if errorlevel 1 goto cleanup
ping -n 2 127.0.0.1 >nul
goto wait_node

:cleanup
call :kill_recorded
set "RC=%EXIT_CODE%"
endlocal & exit /b %RC%

:record_worker_pid
del /f /q "%BOOTH_LASTPID%" >nul 2>&1
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $proc=Get-CimInstance Win32_Process -Filter ('ProcessId=' + $PID); if (-not $proc -or -not $proc.ParentProcessId) { exit 1 }; $id=[string]$proc.ParentProcessId; $enc=[System.Text.Encoding]::ASCII; [System.IO.File]::WriteAllText($env:BOOTH_LASTPID, $id + [char]13 + [char]10, $enc)"
if errorlevel 1 exit /b 1
call :read_last_pid
if errorlevel 1 exit /b 1
set "WORKER_PID=!LAUNCH_PID!"
del /f /q "%BOOTH_LASTPID%" >nul 2>&1
exit /b 0

:read_last_pid
set "LAUNCH_PID="
if not exist "%BOOTH_LASTPID%" exit /b 1
set "LAUNCH_LINE="
for /f "usebackq delims=" %%p in ("%BOOTH_LASTPID%") do set "LAUNCH_LINE=%%p"
call :is_digits "!LAUNCH_LINE!"
if errorlevel 1 exit /b 1
set "LAUNCH_PID=!LAUNCH_LINE!"
exit /b 0

:is_digits
set "PROBE=%~1"
if not defined PROBE exit /b 1
for /f "delims=0123456789" %%x in ("%PROBE%") do exit /b 1
exit /b 0

:start_supervisor
set "BOOTH_CMD=/d /c start.cmd __supervisor %WORKER_PID%"
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $psi=New-Object System.Diagnostics.ProcessStartInfo; $psi.FileName='cmd.exe'; $psi.Arguments=$env:BOOTH_CMD; $psi.WorkingDirectory=$env:BOOTH_DIR; $psi.UseShellExecute=$true; $psi.WindowStyle=[System.Diagnostics.ProcessWindowStyle]::Hidden; $p=[System.Diagnostics.Process]::Start($psi); if (-not $p -or -not $p.Id) { exit 1 }"
if errorlevel 1 exit /b 1
exit /b 0

:request_launch
del /f /q "%BOOTH_LASTPID%" >nul 2>&1
powershell -NoProfile -Command "$enc=[System.Text.Encoding]::ASCII; [System.IO.File]::WriteAllText($env:BOOTH_REQUEST, $env:BOOTH_CMD + [char]13 + [char]10, $enc)"
if errorlevel 1 exit /b 1
for /l %%i in (1,1,30) do (
  if exist "%BOOTH_LASTPID%" (
    call :read_last_pid
    if not errorlevel 1 exit /b 0
  )
  ping -n 2 127.0.0.1 >nul
)
exit /b 1

:kill_recorded
if defined BOOTH_REQUEST del /f /q "%BOOTH_REQUEST%" >nul 2>&1
if defined BOOTH_LAUNCHING (
  for /l %%i in (1,1,30) do (
    if not exist "%BOOTH_LAUNCHING%" goto :kill_now
    ping -n 2 127.0.0.1 >nul
  )
)
:kill_now
if defined BOOTH_PIDFILE if exist "%BOOTH_PIDFILE%" (
  for /f "usebackq delims=" %%p in ("%BOOTH_PIDFILE%") do call :kill_one %%p
)
if defined BOOTH_LASTPID if exist "%BOOTH_LASTPID%" (
  for /f "usebackq delims=" %%p in ("%BOOTH_LASTPID%") do call :kill_one %%p
)
if defined AI_PID call :kill_one !AI_PID!
if defined NODE_PID call :kill_one !NODE_PID!
exit /b 0

:kill_one
call :is_digits "%~1"
if errorlevel 1 exit /b 0
taskkill /PID %~1 /T /F >nul 2>&1
exit /b 0

:powershell_start_record
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $psi=New-Object System.Diagnostics.ProcessStartInfo; $psi.FileName='cmd.exe'; $psi.Arguments=$env:BOOTH_CMD; $psi.WorkingDirectory=$env:BOOTH_DIR; $psi.UseShellExecute=$true; $psi.WindowStyle=[System.Diagnostics.ProcessWindowStyle]::Hidden; $p=[System.Diagnostics.Process]::Start($psi); if (-not $p -or -not $p.Id) { exit 1 }; $id=[string]$p.Id; $enc=[System.Text.Encoding]::ASCII; try { [System.IO.File]::AppendAllText($env:BOOTH_PIDFILE, $id + [char]13 + [char]10, $enc); [System.IO.File]::WriteAllText($env:BOOTH_LASTPID, $id + [char]13 + [char]10, $enc) } catch { & taskkill.exe /PID $p.Id /T /F | Out-Null; exit 1 }"
set "RC=%ERRORLEVEL%"
exit /b %RC%

:pid_alive
set "CHECK_PID=%~1"
if not defined CHECK_PID exit /b 1
tasklist /FI "PID eq %CHECK_PID%" /FO CSV /NH > "%BOOTH_DIR%\.ai-data\pid-check-%CHECK_PID%.txt" 2>nul
findstr /c:"%CHECK_PID%" "%BOOTH_DIR%\.ai-data\pid-check-%CHECK_PID%.txt" >nul
set "RC=%ERRORLEVEL%"
del /f /q "%BOOTH_DIR%\.ai-data\pid-check-%CHECK_PID%.txt" >nul 2>&1
exit /b %RC%

:run_ai
python tools/run_ai.py 1> ".ai-data\run_ai.log" 2>&1
set "RC=%ERRORLEVEL%"
exit /b %RC%

:run_node
npx next start -H 127.0.0.1 -p %~2
set "RC=%ERRORLEVEL%"
exit /b %RC%

:supervisor
set "WATCH=%~2"
call :is_digits "%WATCH%"
if errorlevel 1 exit /b 1
set "BOOTH_DIR=%CD%"
set "BOOTH_PIDFILE=%CD%\.ai-data\booth-pids-%WATCH%.txt"
set "BOOTH_LASTPID=%CD%\.ai-data\last-child-%WATCH%.pid"
set "BOOTH_REQUEST=%CD%\.ai-data\launch-request-%WATCH%.txt"
set "BOOTH_LAUNCHING=%CD%\.ai-data\launching-%WATCH%.txt"
:supervisor_wait
call :pid_alive %WATCH%
if errorlevel 1 goto :supervisor_stop
call :supervisor_take_request
call :pid_alive %WATCH%
if errorlevel 1 goto :supervisor_stop
ping -n 2 127.0.0.1 >nul
goto :supervisor_wait

:supervisor_take_request
if not defined BOOTH_REQUEST exit /b 0
if not exist "%BOOTH_REQUEST%" exit /b 0
set "REQ="
for /f "usebackq delims=" %%r in ("%BOOTH_REQUEST%") do set "REQ=%%r"
del /f /q "%BOOTH_REQUEST%" >nul 2>&1
if not defined REQ exit /b 0
echo.>"%BOOTH_LAUNCHING%"
set "BOOTH_CMD=!REQ!"
call :powershell_start_record
del /f /q "%BOOTH_LAUNCHING%" >nul 2>&1
exit /b 0

:supervisor_stop
if defined BOOTH_PIDFILE if exist "%BOOTH_PIDFILE%" (
  for /f "usebackq delims=" %%p in ("%BOOTH_PIDFILE%") do call :kill_one %%p
)
if defined BOOTH_LASTPID if exist "%BOOTH_LASTPID%" (
  for /f "usebackq delims=" %%p in ("%BOOTH_LASTPID%") do call :kill_one %%p
)
del /f /q "%BOOTH_PIDFILE%" "%BOOTH_LASTPID%" "%BOOTH_REQUEST%" "%BOOTH_LAUNCHING%" >nul 2>&1
exit /b 0
