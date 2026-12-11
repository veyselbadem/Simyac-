param(
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $RootDir

$LlamaExe  = Join-Path $RootDir "bin\llama-server.exe"
$Model08B  = Join-Path $RootDir "models\qwen3.5-0.8b-q4_k_m.gguf"
$Model9B   = Join-Path $RootDir "models\qwen3.5-9b-q4.gguf"
$PythonExe = Join-Path $RootDir ".venv\Scripts\python.exe"

foreach ($req in @($LlamaExe, $Model08B, $Model9B, $PythonExe)) {
    if (-not (Test-Path $req)) {
        throw "Gerekli dosya bulunamadi: $req"
    }
}

function Wait-EndpointReady {
    param(
        [string]$Url,
        [string]$Label,
        [int]$TimeoutSec = 90
    )
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        try {
            $res = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2
            if ($res.StatusCode -eq 200) {
                Write-Host "  [HAZIR] $Label -> $Url" -ForegroundColor Green
                return $true
            }
        } catch {
            Start-Sleep -Seconds 1
        }
    }
    Write-Host "  [ZAMAN ASIMI] $Label yanit vermedi ($Url)" -ForegroundColor Red
    return $false
}

# Once acik kalan eski surecleri temizle (VRAM cakismasini onler)
& (Join-Path $RootDir "stop_simyaci.ps1")

Write-Host "`n1/3 - Qwen3.5-0.8B (CPU, Port 8089) baslatiliyor..." -ForegroundColor Cyan
Start-Process -FilePath $LlamaExe -WorkingDirectory $RootDir -WindowStyle Minimized -ArgumentList @(
    "-m", $Model08B,
    "--host", "127.0.0.1",
    "--port", "8089",
    "-ngl", "0",
    "--parallel", "2",
    "-c", "4096"
)

Write-Host "2/3 - Qwen3.5-9B (GPU RTX 5060, --parallel 1, Port 8088) baslatiliyor..." -ForegroundColor Cyan
Start-Process -FilePath $LlamaExe -WorkingDirectory $RootDir -WindowStyle Minimized -ArgumentList @(
    "-m", $Model9B,
    "--host", "127.0.0.1",
    "--port", "8088",
    "--parallel", "1",
    "-c", "8192"
)

Write-Host "`nDil modelleri yukleniyor..." -ForegroundColor Yellow
$ok08 = Wait-EndpointReady -Url "http://127.0.0.1:8089/health" -Label "Qwen3.5-0.8B (CPU)" -TimeoutSec 60
$ok9  = Wait-EndpointReady -Url "http://127.0.0.1:8088/health" -Label "Qwen3.5-9B (GPU)"   -TimeoutSec 90

if (-not ($ok08 -and $ok9)) {
    Write-Host "Model sunucularindan biri baslatilamadi. Kucultulmus pencerelerdeki loglari kontrol edin." -ForegroundColor Red
    exit 1
}

Write-Host "`n3/3 - Simyaci Web Arayuzu (FastAPI, Port 8091) baslatiliyor..." -ForegroundColor Cyan
Start-Process -FilePath $PythonExe -WorkingDirectory $RootDir -WindowStyle Minimized -ArgumentList @(
    "-m", "uvicorn", "simyaci.web.server:app",
    "--host", "127.0.0.1",
    "--port", "8091"
)

$okWeb = Wait-EndpointReady -Url "http://127.0.0.1:8091/" -Label "Simyaci Web UI" -TimeoutSec 30

if ($okWeb) {
    Write-Host "`nSimyaci tamamen hazir: http://127.0.0.1:8091" -ForegroundColor Green
    if (-not $NoBrowser) {
        Start-Process "http://127.0.0.1:8091"
    }
}
