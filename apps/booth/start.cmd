@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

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

start /b "" python tools/run_ai.py 1>.ai-data\run_ai.log 2>&1
set AI_PID=
for /f "skip=1 tokens=1" %%p in ('wmic process where "CommandLine like '%%run_ai.py%%'" get ProcessId 2^>nul') do (
  if not "%%p"=="" if not defined AI_PID set AI_PID=%%p
)

set ready=0
for /l %%i in (1,1,240) do (
  findstr /c:READY .ai-data\run_ai.log >nul 2>&1 && set ready=1 && goto ai_ready
  if defined AI_PID (
    tasklist /FI "PID eq !AI_PID!" 2>nul | find "!AI_PID!" >nul || (
      echo The AI service stopped while starting. See apps/booth/.ai-data/run_ai.log
      goto cleanup
    )
  )
  ping -n 2 127.0.0.1 >nul
)
:ai_ready
if !ready! neq 1 (
  echo The AI service did not become ready.
  goto cleanup
)

start /b "" npx next start -H 127.0.0.1 -p %APP_PORT%
set NODE_PID=
ping -n 2 127.0.0.1 >nul
for /f "skip=1 tokens=1" %%p in ('wmic process where "CommandLine like '%%next start%%'" get ProcessId 2^>nul') do (
  if not "%%p"=="" if not defined NODE_PID set NODE_PID=%%p
)

set URL=http://127.0.0.1:%APP_PORT%
start "" chrome %URL%

:wait_node
if not defined NODE_PID goto cleanup
tasklist /FI "PID eq !NODE_PID!" 2>nul | find "!NODE_PID!" >nul && (
  ping -n 2 127.0.0.1 >nul
  goto wait_node
)

:cleanup
if defined AI_PID taskkill /PID !AI_PID! /T /F >nul 2>&1
if defined NODE_PID taskkill /PID !NODE_PID! /T /F >nul 2>&1
endlocal