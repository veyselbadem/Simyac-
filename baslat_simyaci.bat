@echo off
cd /d C:\Simyaci
start /B "" "C:\Simyaci\.venv\Scripts\python.exe" -m simyaci --web --port 8090
timeout /t 2 /nobreak >nul
start "" msedge --app=http://127.0.0.1:8090
