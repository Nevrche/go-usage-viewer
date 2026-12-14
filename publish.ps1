$ErrorActionPreference = 'Stop'
$repo = 'C:\Users\Server\funpay\usage-site'
$python = 'C:\OpenWebUI\venv\Scripts\python.exe'
$monitorFile = 'C:\Users\Server\funpay\monitor-api-key.txt'
$log = Join-Path $repo 'publish.log'

# Rotate the log so it does not grow forever.
if (Test-Path $log) {
    if ((Get-Item $log).Length -gt 1MB) {
        Move-Item $log "$log.old" -Force
    }
}

function Write-Log($message) {
    $line = "{0} {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $message
    Add-Content -LiteralPath $log -Value $line
    Write-Host $line
}

try {
    $env:OC_MONITOR_KEY = (Get-Content $monitorFile | Where-Object { $_ -match '^oc_sk_' }).Trim()
    if (-not $env:OC_MONITOR_KEY) { throw "No monitor key found in $monitorFile" }

    Set-Location $repo
    & $python "$repo\scripts\update_usage.py" *>> $log
    if ($LASTEXITCODE -ne 0) { throw "update_usage.py exited with $LASTEXITCODE" }

    git add docs/usage.json
    git diff --cached --quiet
    if ($LASTEXITCODE -eq 0) {
        Write-Log "No usage change; nothing to publish."
        exit 0
    }

    git commit -m ("Update usage snapshot {0}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm')) *>> $log
    git push origin main *>> $log
    if ($LASTEXITCODE -ne 0) { throw "git push exited with $LASTEXITCODE" }
    Write-Log "Published updated usage snapshot."
    exit 0
}
catch {
    Write-Log ("FAILED: " + $_.Exception.Message)
    exit 1
}
