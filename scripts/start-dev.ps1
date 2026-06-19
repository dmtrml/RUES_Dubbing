param(
    [int]$ApiPort = 8000,
    [int]$WebPort = 3000,
    [switch]$WithWorker
)

$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$ApiDir = Join-Path $Root "apps\api"
$WebDir = Join-Path $Root "apps\web"
$Python = Join-Path $ApiDir ".venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $Python)) {
    throw "Backend venv not found. Run setup from README.md first."
}

if (-not (Test-Path -LiteralPath (Join-Path $WebDir "node_modules"))) {
    throw "Frontend node_modules not found. Run npm install in apps\web first."
}

Start-Process powershell.exe -WorkingDirectory $ApiDir -ArgumentList @(
    "-NoExit",
    "-Command",
    "`"$Python`" -m uvicorn app.main:app --host 127.0.0.1 --port $ApiPort --reload"
)

Start-Process powershell.exe -WorkingDirectory $WebDir -ArgumentList @(
    "-NoExit",
    "-Command",
    "npm run dev -- --hostname 127.0.0.1 --port $WebPort"
)

if ($WithWorker) {
    Start-Process powershell.exe -WorkingDirectory $ApiDir -ArgumentList @(
        "-NoExit",
        "-Command",
        "`"$Python`" -m app.worker.main"
    )
}

Write-Host "Started development processes."
Write-Host "Frontend: http://127.0.0.1:$WebPort"
Write-Host "API:      http://127.0.0.1:$ApiPort"
Write-Host "Docs:     http://127.0.0.1:$ApiPort/docs"

