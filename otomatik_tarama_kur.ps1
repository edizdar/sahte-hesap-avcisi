$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$configPath = Join-Path $scriptDir "config.yaml"
$pythonExe = Join-Path $scriptDir ".venv\Scripts\python.exe"
$pythonwExe = Join-Path $scriptDir ".venv\Scripts\pythonw.exe"
$runnerScript = Join-Path $scriptDir "run_scanner.py"

if (-not (Test-Path -LiteralPath $runnerScript)) {
    Write-Error "Tarama betiği bulunamadı: $runnerScript"
    exit 1
}

$pyForConfig = $null
if (Test-Path -LiteralPath $pythonExe) {
    $pyForConfig = $pythonExe
} else {
    $sysPy = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($sysPy) {
        $pyForConfig = $sysPy.Source
    }
}

$times = @("19:00", "20:30", "22:00", "23:30")

if ($pyForConfig -and (Test-Path -LiteralPath $configPath)) {
    $pyCode = "import json, sys, yaml; cfg = yaml.safe_load(open(sys.argv[1], encoding='utf-8')) or {}; s = cfg.get('settings') if isinstance(cfg, dict) else {}; t = s.get('schedule_times') if isinstance(s, dict) else []; print(json.dumps(t if isinstance(t, list) else []))"
    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $raw = & $pyForConfig -c $pyCode $configPath 2>$null
        $pyExit = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prevPref
    }
    if ($pyExit -eq 0 -and $raw) {
        try {
            $parsed = @($raw | ConvertFrom-Json)
            if ($parsed.Count -gt 0) {
                $times = @($parsed | Where-Object { $null -ne $_ } | ForEach-Object { $_.ToString().Trim() })
            }
        } catch {
            Write-Warning "config.yaml içindeki schedule_times okunamadı; varsayılan saatler kullanılacak."
        }
    }
}

$validTimes = @()
$seenTimes = @{}
foreach ($t in $times) {
    if ($t -match '^(?:[01]\d|2[0-3]):[0-5]\d$') {
        if (-not $seenTimes.ContainsKey($t)) {
            $seenTimes[$t] = $true
            $validTimes += $t
        }
    } else {
        Write-Warning "Geçersiz saat atlandı: '$t' (SS:dd biçiminde olmalı)."
    }
}

if ($validTimes.Count -eq 0) {
    Write-Error "Geçerli tarama saati bulunamadı."
    exit 1
}

$execPath = $null
if (Test-Path -LiteralPath $pythonwExe) {
    $execPath = $pythonwExe
} elseif (Test-Path -LiteralPath $pythonExe) {
    $execPath = $pythonExe
} else {
    $sysPyw = Get-Command pythonw.exe -ErrorAction SilentlyContinue
    if ($sysPyw) {
        $execPath = $sysPyw.Source
    } else {
        $sysPy = Get-Command python.exe -ErrorAction SilentlyContinue
        if ($sysPy) {
            $execPath = $sysPy.Source
        }
    }
}

if (-not $execPath) {
    Write-Error "Python bulunamadı (.venv kurulu değil). Önce kurulum.bat dosyasını çalıştırın."
    exit 1
}

$triggers = @($validTimes | ForEach-Object { New-ScheduledTaskTrigger -Daily -At $_ })
$action = New-ScheduledTaskAction -Execute $execPath -Argument ('"' + $runnerScript + '"') -WorkingDirectory $scriptDir
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew

Register-ScheduledTask -TaskName "SahteHesapAvcisi_AksamTarama" -Action $action -Trigger $triggers -Settings $settings -Force | Out-Null
Write-Host ("Otomatik aksam taramasi kuruldu. Her gun: " + ($validTimes -join ", ")) -ForegroundColor Green
