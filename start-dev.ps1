param(
    [ValidateRange(1,65535)][int]$FrontendPort = 5173,
    [ValidateRange(1,65535)][int]$BackendPort = 8000,
    [switch]$StatusOnly
)

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

function Test-WorkbenchApi([string]$BaseUrl) {
    try {
        $health = Invoke-RestMethod -Uri "$BaseUrl/api/health" -TimeoutSec 2
        $setup = Invoke-RestMethod -Uri "$BaseUrl/api/auth/setup" -TimeoutSec 2
        return ($health.status -eq 'ok' -and $setup.available -is [bool])
    } catch { return $false }
}

function Test-WorkbenchVue([string]$BaseUrl) {
    try {
        $page = Invoke-WebRequest -UseBasicParsing -Uri "$BaseUrl/" -TimeoutSec 2
        if ($page.Content -notmatch '/@vite/client') { return $false }
        $component = Invoke-WebRequest -UseBasicParsing -Uri "$BaseUrl/src/App.vue" -TimeoutSec 3
        return ($component.Content.Contains('setupAvailable') -and $component.Content.Contains('open_prepared_revision'))
    } catch { return $false }
}

function Test-LocalListener([int]$Port) {
    $connection = [Net.Sockets.TcpClient]::new()
    try { return ($connection.ConnectAsync('127.0.0.1', $Port).Wait(500) -and $connection.Connected) }
    catch { return $false }
    finally { $connection.Dispose() }
}

if ($FrontendPort -eq $BackendPort) { throw 'Use different frontend and backend ports.' }
$frontendUrl = "http://127.0.0.1:$FrontendPort"
$backendUrl = "http://127.0.0.1:$BackendPort"
$logs = Join-Path $PSScriptRoot 'data\logs'
function Show-WorkbenchStatus {
    Write-Host "Vue frontend : $frontendUrl/"
    Write-Host "FastAPI API  : $backendUrl/docs"
    Write-Host "SQLite       : responding"
    if (Test-Path -LiteralPath $logs) { Write-Host "Backend logs : $logs" }
}
function Watch-BackendLogs {
    $paths = @(
        (Join-Path $logs "fastapi-$BackendPort.access.log")
        (Join-Path $logs "fastapi-$BackendPort.error.log")
    )
    $offsets = @{}
    foreach ($path in $paths) {
        $fileInfo = Get-Item -LiteralPath $path -ErrorAction SilentlyContinue
        $offsets[$path] = if ($fileInfo) { $fileInfo.Length } else { 0 }
    }
    Write-Host 'Following FastAPI request and error logs. Ctrl+C closes this viewer.'
    while (Test-LocalListener $BackendPort) {
        foreach ($path in $paths) {
            if (-not (Test-Path -LiteralPath $path)) { continue }
            try {
                $stream = [IO.File]::Open($path, 'Open', 'Read', 'ReadWrite')
            } catch [IO.IOException] { continue }
            try {
                if ($offsets[$path] -gt $stream.Length) { $offsets[$path] = 0 }
                $stream.Position = $offsets[$path]
                $reader = [IO.StreamReader]::new($stream, [Text.Encoding]::UTF8)
                try {
                    while ($null -ne ($line = $reader.ReadLine())) { Write-Host $line }
                    $offsets[$path] = $stream.Position
                } finally { $reader.Dispose() }
            } finally { $stream.Dispose() }
        }
        Start-Sleep -Milliseconds 700
    }
    Write-Warning "FastAPI stopped listening on $backendUrl."
}
$frontendRunning = Test-LocalListener $FrontendPort
if ($frontendRunning -and -not (Test-WorkbenchVue $frontendUrl)) {
    throw "Port $FrontendPort belongs to another service. Use -FrontendPort 5174 -BackendPort 8001."
}
if ($frontendRunning -and (Test-WorkbenchApi $frontendUrl) -and (Test-WorkbenchApi $backendUrl)) {
    Write-Host 'Connected to the running Contract Workbench:'
    Show-WorkbenchStatus
    if (-not $StatusOnly) { Watch-BackendLogs }
    exit 0
}
if ($StatusOnly) { throw 'Vue and FastAPI are not both running.' }
$backendRunning = Test-LocalListener $BackendPort
if ($backendRunning -and -not (Test-WorkbenchApi $backendUrl)) {
    throw "Port $BackendPort belongs to another service. Use -FrontendPort 5174 -BackendPort 8001."
}
if (-not $frontendRunning -and -not (Test-Path -LiteralPath '.\node_modules\vite\bin\vite.js')) {
    npm.cmd ci
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

$env:CONTRACT_SETUP_ORIGIN = $frontendUrl
$env:CONTRACT_LOCAL_ROLES = '1'
$env:CONTRACT_BACKEND_PORT = "$BackendPort"
$env:PYTHONUNBUFFERED = '1'
if (Test-Path -LiteralPath '.\data\harness-site') {
    $harnessPath = (Resolve-Path -LiteralPath '.\data\harness-site').Path
    $env:PYTHONPATH = (@($harnessPath, $env:PYTHONPATH) | Where-Object { $_ }) -join [IO.Path]::PathSeparator
}
$backend = $null
$result = 0
try {
    if (-not $backendRunning) {
        New-Item -ItemType Directory -Path $logs -Force | Out-Null
        $backend = Start-Process -FilePath (Get-Command python.exe).Source -WindowStyle Hidden -PassThru `
            -ArgumentList "-m uvicorn main:app --host 127.0.0.1 --port $BackendPort --reload" -WorkingDirectory $PSScriptRoot `
            -RedirectStandardOutput (Join-Path $logs "fastapi-$BackendPort.access.log") `
            -RedirectStandardError (Join-Path $logs "fastapi-$BackendPort.error.log")
        $ready = $false
        for ($attempt = 0; $attempt -lt 20; $attempt++) {
            if ($backend.HasExited) { throw "FastAPI exited. Check Python dependencies and port $BackendPort." }
            if ((Test-LocalListener $BackendPort) -and (Test-WorkbenchApi $backendUrl)) { $ready = $true; break }
            Start-Sleep -Milliseconds 250
        }
        if (-not $ready) { throw "FastAPI did not start on port $BackendPort." }
    }
    if ($frontendRunning) {
        if (-not (Test-WorkbenchApi $frontendUrl)) { throw 'The existing Vue server uses a different backend port.' }
        Show-WorkbenchStatus
        if ($backend) {
            Watch-BackendLogs
            $result = if ($backend.HasExited) { $backend.ExitCode } else { 1 }
        }
    } else {
        Write-Host "FastAPI : $backendUrl/docs"
        Write-Host "Backend logs : $logs"
        npm.cmd run dev -- --port $FrontendPort --strictPort
        $result = $LASTEXITCODE
    }
} finally {
    if ($backend -and -not $backend.HasExited) { Stop-Process -Id $backend.Id }
}
exit $result
