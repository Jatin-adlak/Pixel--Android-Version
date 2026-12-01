$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $project 'backend'
$python = Join-Path $backend '.venv/Scripts/python.exe'
$frontend = Join-Path $project 'frontend'
$expo = Join-Path $frontend 'node_modules/.bin/expo.cmd'
$apiOrigin = 'http://127.0.0.1:8003'
$webOrigin = 'http://127.0.0.1:8083'
$logs = Join-Path $project '.local/inbox-preview'
if (!(Test-Path -LiteralPath $python) -or !(Test-Path -LiteralPath $expo)) {
    throw 'Run Setup PIXEL.bat to install the project dependencies first.'
}
New-Item -ItemType Directory -Force -Path $logs | Out-Null
$server = Start-Process -FilePath $python -ArgumentList @('-u', 'notification_preview.py') -WorkingDirectory $backend -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logs 'backend.log') -RedirectStandardError (Join-Path $logs 'backend-errors.log')
try {
    $ready = $false
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        if ($server.HasExited) { throw "Inbox backend exited. See $logs." }
        try {
            $response = Invoke-RestMethod "$apiOrigin/health/" -TimeoutSec 2
            if ($response.status -eq 'ok') { $ready = $true; break }
        } catch {
            Start-Sleep -Milliseconds 500
        }
    }
    if (!$ready) { throw "Inbox backend did not start. See $logs." }

    $env:EXPO_PUBLIC_API_URL = $apiOrigin
    $env:EXPO_PUBLIC_WEB_URL = $webOrigin
    $env:BROWSER = 'none'
    $env:EXPO_OFFLINE = '1'
    $env:CI = '1'
    Write-Host "Open $webOrigin after Expo starts. The inbox uses the local sample database."
    Push-Location $frontend
    try {
        & npm.cmd run web -- --port 8083 --localhost
        if ($LASTEXITCODE) { throw "Expo exited with code $LASTEXITCODE." }
    } finally {
        Pop-Location
    }
} finally {
    if (!$server.HasExited) { Stop-Process -Id $server.Id }
}
