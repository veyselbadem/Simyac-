$root = "C:\Simyaci"
$llama = "$root\bin\llama-server.exe"
$py = "$root\.venv\Scripts\python.exe"

if (-not (Test-Path $llama)) {
    Write-Host "HATA: $llama bulunamadi." -ForegroundColor Red
    exit 1
}

# 1. CPU Reflex (Port 8089)
Start-Process -FilePath $llama -ArgumentList @(
    "-m", "$root\models\qwen3.5-0.8b-q4_k_m.gguf",
    "--port", "8089",
    "-ngl", "0",
    "-c", "8192"
)

# 2. GPU Orchestrator (Port 8088)
Start-Process -FilePath $llama -ArgumentList @(
    "-m", "$root\models\qwen3.5-9b-q4.gguf",
    "--port", "8088",
    "-ngl", "99",
    "-c", "8192"
)

Start-Sleep -Seconds 3

# 3. Simyaci Web Sunucusu (Port 8091)
Start-Process -FilePath $py -ArgumentList @(
    "-m", "uvicorn", "simyaci.web.server:app",
    "--host", "127.0.0.1",
    "--port", "8091"
)

Write-Host "Servisler baslatildi -> http://127.0.0.1:8091" -ForegroundColor Green
