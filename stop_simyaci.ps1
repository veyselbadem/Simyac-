$ErrorActionPreference = "SilentlyContinue"
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Ports = @(8091, 8088, 8089)

Write-Host "Simyaci servisleri durduruluyor..." -ForegroundColor Yellow

foreach ($port in $Ports) {
    $pids = Get-NetTCPConnection -LocalPort $port -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty OwningProcess -Unique
    foreach ($procId in $pids) {
        if ($procId -and $procId -gt 0) {
            Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
            Write-Host "  [KAPATILDI] Port $port (PID: $procId)" -ForegroundColor DarkGray
        }
    }
}

# Henuz porta baglanmamis yukleme asamasindaki llama-server sureclerini de temizle
$LlamaExe = Join-Path $RootDir "bin\llama-server.exe"
Get-Process -Name "llama-server" -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -eq $LlamaExe } |
    ForEach-Object {
        Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue
        Write-Host "  [KAPATILDI] llama-server.exe (PID: $($_.Id))" -ForegroundColor DarkGray
    }

Start-Sleep -Milliseconds 500
Write-Host "Tum Simyaci servisleri durduruldu." -ForegroundColor Green
