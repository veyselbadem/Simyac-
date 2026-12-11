$ErrorActionPreference = "SilentlyContinue"
Write-Host "=== SIMYACI & YAZAR SERVIS DURUMU (SALT-OKUNUR) ===" -ForegroundColor Cyan

$services = @(
    @{ Port = 8000; Name = "Yazar Web / API";     Url = "http://127.0.0.1:8000/" },
    @{ Port = 8088; Name = "Qwen3.5-9B (GPU)";    Url = "http://127.0.0.1:8088/health" },
    @{ Port = 8089; Name = "Qwen3.5-0.8B (CPU)";  Url = "http://127.0.0.1:8089/health" },
    @{ Port = 8091; Name = "Simyaci Web UI";      Url = "http://127.0.0.1:8091/api/status" }
)

foreach ($svc in $services) {
    $conn = Get-NetTCPConnection -LocalPort $svc.Port -State Listen | Select-Object -First 1
    $procId = if ($conn) { $conn.OwningProcess } else { "-" }
    $cpuSec = "-"
    if ($conn) {
        $p = Get-Process -Id $conn.OwningProcess
        if ($p) { $cpuSec = "{0:N1}s CPU" -f $p.CPU }
    }

    try {
        $res = Invoke-WebRequest -Uri $svc.Url -UseBasicParsing -TimeoutSec 2
        Write-Host ("  [CALISIYOR] Port {0} | PID: {1,-6} | {2,-18} | HTTP {3} ({4})" -f $svc.Port, $procId, $svc.Name, $res.StatusCode, $cpuSec) -ForegroundColor Green
    } catch {
        if ($conn) {
            Write-Host ("  [MESGUL]    Port {0} | PID: {1,-6} | {2,-18} | Aktif islemde ({3})" -f $svc.Port, $procId, $svc.Name, $cpuSec) -ForegroundColor Yellow
        } else {
            Write-Host ("  [KAPALI]    Port {0} | PID: -      | {1,-18} | Dinlemede degil" -f $svc.Port, $svc.Name) -ForegroundColor DarkGray
        }
    }
}

$active8088 = Get-NetTCPConnection -LocalPort 8088 -State Established
Write-Host ("`n  8088 Aktif Baglanti Sayisi: {0}" -f @($active8088).Count) -ForegroundColor Cyan

Write-Host "`n=== RTX 5060 GPU & VRAM ===" -ForegroundColor Cyan
if (Get-Command nvidia-smi) {
    $gpu = (nvidia-smi --query-gpu=memory.used,memory.free,memory.total,utilization.gpu,temperature.gpu --format=csv,noheader,nounits).Split(",")
    if ($gpu.Count -ge 5) {
        Write-Host ("  VRAM : {0} MiB / {1} MiB (Bos: {2} MiB)" -f $gpu[0].Trim(), $gpu[2].Trim(), $gpu[1].Trim()) -ForegroundColor Yellow
        Write-Host ("  GPU  : %{0} yuk | {1} C" -f $gpu[3].Trim(), $gpu[4].Trim()) -ForegroundColor Gray
    }
}