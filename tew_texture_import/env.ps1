# Dot-source before running any tool:   . .\env.ps1
# Machine paths come from env.local.ps1 (see env.example.ps1).
$StemRoot = $PSScriptRoot
$localEnv = Join-Path $StemRoot 'env.local.ps1'
if (Test-Path -LiteralPath $localEnv) { . $localEnv }
else { Write-Warning 'No env.local.ps1. Copy env.example.ps1 to env.local.ps1 and edit it.' }
$env:TEW_STEM = Join-Path $StemRoot 'local\stem'
$activate = Join-Path $StemRoot '.venv\Scripts\Activate.ps1'
if (Test-Path -LiteralPath $activate) {
    . $activate
    $global:py = Join-Path $StemRoot '.venv\Scripts\python.exe'
} else { Write-Warning 'No .venv. Run: python -m venv .venv, then pip install -r requirements.txt' }
Write-Host "STEM env set. TEW_WORK=$env:TEW_WORK"
