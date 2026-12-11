$ErrorActionPreference = "SilentlyContinue"
Write-Host "=== SIMYACI GUVENLI DURDURMA (YAZAR KORUMALI) ===" -ForegroundColor Cyan

# 8000 (Yazar) ve 8088 (GPU LLM) sureclerini koruma listesine al
$protectedPids = @()
foreach ($pPort in @(8000, 8088)) {
    $pConns = Get-NetTCPConnection -LocalPort $pPort -State Listen
    if ($pConns) {
        $protectedPids += ($pConns | Select-Object -ExpandProperty OwningProcess -Unique)
    }
}

$targets = @(
    @{ Port = 8091; Name = "Simyaci Web UI (FastAPI)" },
    @{ Port = 8089; Name = "Qwen3.5-0.8B (CPU)" }
)

foreach ($t in $targets) {
    $conns = Get-NetTCPConnection -LocalPort $t.Port -State Listen
    if (-not $conns) {
        Write-Host ("  [ZATEN KAPALI] Port {0} | {1}" -f $t.Port, $t.Name) -ForegroundColor DarkGray
        continue
    }
    $pids = $conns | Select-Object -ExpandProperty OwningProcess -Unique
    foreach ($targetPid in $pids) {
        if ($protectedPids -contains $targetPid) {
            Write-Host ("  [KORUNDU]      Port {0} | PID {1} Yazar/8088 ile ortak, kapatilmadi." -f $t.Port, $targetPid) -ForegroundColor Yellow
            continue
        }
        Stop-Process -Id $targetPid -Force
        Write-Host ("  [KAPATILDI]    Port {0} | PID {1} | {2}" -f $t.Port, $targetPid, $t.Name) -ForegroundColor Green
    }
}

Write-Host "`n  Korunan Servisler: Port 8000 (Yazar) ve Port 8088 (Qwen3.5-9B) kesintisiz devam ediyor." -ForegroundColor Cyan