$ErrorActionPreference = "SilentlyContinue"
Write-Host "=== SIMYACI GUVENLI BASLATMA (YAZAR KORUMALI) ===" -ForegroundColor Cyan

function Test-PortReady([int]$Port, [string]$Url) {
    $conn = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $conn) { return $false }
    try {
        $res = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2
        return ($res.StatusCode -eq 200)
    } catch {
        return $true
    }
}

# Korunan servislerin durumunu bilgi amacli goster (mudahale etmez)
foreach ($p in @(8000, 8088)) {
    $c = Get-NetTCPConnection -LocalPort $p -State Listen | Select-Object -First 1
    if ($c) {
        Write-Host ("  [KORUNUYOR]     Port {0} | PID {1} aktif (dokunulmadi)" -f $p, $c.OwningProcess) -ForegroundColor DarkCyan
    }
}

# 1) Port 8089 (Qwen3.5-0.8B CPU) kontrolu ve baslatma
if (Test-PortReady -Port 8089 -Url "http://127.0.0.1:8089/health") {
    Write-Host "  [ZATEN ACIK]    Port 8089 | Qwen3.5-0.8B (CPU) hazir." -ForegroundColor Yellow
} else {
    $exe8089 = 'C:\Simyaci\bin\llama-server.exe'
    $args8089 = '-m C:\Simyaci\models\qwen3.5-0.8b-q4_k_m.gguf --host 127.0.0.1 --port 8089 -ngl 0 --parallel 2 -c 4096'
    if (Test-Path $exe8089) {
        Start-Process -FilePath $exe8089 -ArgumentList $args8089 -WindowStyle Minimized
        Write-Host "  [BASLATILDI]    Port 8089 | Qwen3.5-0.8B (CPU) yukleniyor..." -ForegroundColor Green
    } else {
        Write-Host "  [UYARI]         8089 calistiricisi bulunamadi: $exe8089" -ForegroundColor Red
    }
}

# 2) Port 8091 (Simyaci Web UI) kontrolu ve baslatma
if (Test-PortReady -Port 8091 -Url "http://127.0.0.1:8091/api/status") {
    Write-Host "  [ZATEN ACIK]    Port 8091 | Simyaci Web UI (http://127.0.0.1:8091) hazir." -ForegroundColor Yellow
} else {
    Start-Process -FilePath "C:\Simyaci\.venv\Scripts\python.exe" -WorkingDirectory "C:\Simyaci" -WindowStyle Minimized -ArgumentList @(
        "-m", "uvicorn", "simyaci.web.server:app",
        "--host", "127.0.0.1",
        "--port", "8091"
    )
    Start-Sleep -Seconds 2
    Write-Host "  [BASLATILDI]    Port 8091 | Simyaci Web UI (http://127.0.0.1:8091)" -ForegroundColor Green
}

Write-Host "
  Tarayici Adresi: http://127.0.0.1:8091" -ForegroundColor Cyan