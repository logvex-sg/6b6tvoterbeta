@echo off
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 "%~dp06b6t_voter_v2.py" %*
) else (
    python "%~dp06b6t_voter_v2.py" %*
)
if errorlevel 1 pause
