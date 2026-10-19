# Start the Detecto backend and frontend together for a local demo (Windows).
#
#   .\run_dev.ps1
#
# Requires the one-time setup described in README.md (venv + pip install + npm install).

$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
$Backend = Join-Path $Root 'backend'
$Frontend = Join-Path $Root 'frontend'

$venvPython = Join-Path $Backend '.venv\Scripts\uvicorn.exe'
if (-not (Test-Path $venvPython)) {
    Write-Error "backend\.venv not found. See README section 7."
    exit 1
}
if (-not (Test-Path (Join-Path $Frontend 'node_modules'))) {
    Write-Error "frontend\node_modules not found. Run 'cd frontend; npm install'."
    exit 1
}
if (-not (Test-Path (Join-Path $Backend '.env'))) {
    Write-Host 'Copying .env.example to .env (edit RESET_TOKEN before real use)'
    Copy-Item (Join-Path $Backend '.env.example') (Join-Path $Backend '.env')
}

Write-Host 'Starting backend on http://127.0.0.1:8000 ...'
$backendProc = Start-Process -FilePath $venvPython `
    -ArgumentList 'app.main:app', '--reload' `
    -WorkingDirectory $Backend -PassThru

Start-Sleep -Seconds 6

Write-Host 'Starting frontend on http://localhost:5173 ...'
$frontendProc = Start-Process -FilePath 'npm' `
    -ArgumentList 'run', 'dev' `
    -WorkingDirectory $Frontend -PassThru

Write-Host ''
Write-Host 'Open http://localhost:5173  (press Ctrl+C, then close the spawned windows to stop)'
Write-Host ''

try {
    Wait-Process -Id $backendProc.Id
} finally {
    Stop-Process -Id $backendProc.Id   -ErrorAction SilentlyContinue
    Stop-Process -Id $frontendProc.Id  -ErrorAction SilentlyContinue
}
