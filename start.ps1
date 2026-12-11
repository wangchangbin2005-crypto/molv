param(
    [ValidateRange(1,65535)][int]$Port = 8765,
    [string]$SetupOrganization
)

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = 'python'
if (Test-Path -LiteralPath '.\venv\Scripts\python.exe') {
    $venvPython = (Resolve-Path -LiteralPath '.\venv\Scripts\python.exe').Path
    & $venvPython -c 'from importlib.util import find_spec; raise SystemExit(0 if all(find_spec(p) for p in (''fastapi'', ''uvicorn'', ''pdfplumber'')) else 1)'
    if ($LASTEXITCODE -eq 0) { $python = $venvPython }
}
& $python -c 'import fastapi, uvicorn, pdfplumber'
if ($LASTEXITCODE -ne 0) { throw 'Install the dependencies with: python -m pip install -r requirements.txt' }
if ($SetupOrganization) {
    & $python manage.py setup $SetupOrganization
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
if (-not (Test-Path -LiteralPath '.\dist\index.html')) {
    throw 'Build the frontend with: npm install; npm run build'
}
if (Test-Path -LiteralPath '.\data\harness-site') {
    $harnessPath = (Resolve-Path -LiteralPath '.\data\harness-site').Path
    $env:PYTHONPATH = (@($harnessPath, $env:PYTHONPATH) | Where-Object { $_ }) -join [IO.Path]::PathSeparator
}
$env:CONTRACT_SETUP_ORIGIN = "http://127.0.0.1:$Port"
$env:CONTRACT_LOCAL_ROLES = '1'
& $python -m uvicorn main:app --host 127.0.0.1 --port $Port
exit $LASTEXITCODE
