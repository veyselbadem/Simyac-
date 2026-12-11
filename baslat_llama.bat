@echo off
chcp 65001 >nul
title Simyaci - Llama Server (8088)
echo Qwen3.5-9B 127.0.0.1:8088 portunda baslatiliyor...
"C:\aillame-llama\llama-server.exe" ^
  -m "C:\Users\veyse\OneDrive\Desktop\ALMALA~1\yazar\models\ync\QWEN3~1.5-9\QWEN35~1.GGU" ^
  --host 127.0.0.1 ^
  --port 8088 ^
  -ngl 99 ^
  -c 8192
pause
