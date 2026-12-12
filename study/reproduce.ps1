[CmdletBinding()]
param(
    [ValidateSet("cpu","cuda")][string]$Backend = "cpu",
    [ValidateRange(1,64)][int]$Workers = 5,
    [string]$OutputDirectory = "",
    [switch]$Refit,
    [switch]$WheelsOnly
)
$ErrorActionPreference = "Stop"
function Invoke-BetterGarchPython {
    param([Parameter(Mandatory)][string[]]$Arguments)
    & $PythonPath @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Python failed with exit code $LASTEXITCODE" }
}
Push-Location -LiteralPath $PSScriptRoot
$OriginalUtf8 = $env:PYTHONUTF8
$OriginalBlas = $env:OPENBLAS_NUM_THREADS
$OriginalOmp = $env:OMP_NUM_THREADS
try {
    $env:PYTHONUTF8 = "1"
    $env:OPENBLAS_NUM_THREADS = "1"
    $env:OMP_NUM_THREADS = "1"
    $PythonPath = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $PythonPath)) {
        & py -3.12 -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw "Cannot create the Python 3.12 environment" }
    }
    Invoke-BetterGarchPython -Arguments @("tools/verify_freeze.py")
    Invoke-BetterGarchPython -Arguments @("-m","pip","install","-r","requirements-build.txt","-r","requirements-reproduction.txt")
    Invoke-BetterGarchPython -Arguments @("build_wheels.py","--target","both")
    if ($WheelsOnly) { return }
    Invoke-BetterGarchPython -Arguments @("-m","pip","install","--no-deps","--force-reinstall","dist/better_garch-0.7.0-py3-none-win_amd64.whl")
    Invoke-BetterGarchPython -Arguments @("-m","better_garch.v07","verify")
    Invoke-BetterGarchPython -Arguments @("-m","unittest","discover","-s","tests","-v")
    if ($Backend -eq "cuda") { $Workers = 1 }
    if (-not $OutputDirectory) {
        $OutputDirectory = if ($Backend -eq "cuda") { "replay7-gpu" } else { "replay7" }
    }
    $RunArgs = @("-m","better_garch.v07","all","--backend",$Backend,"--workers","$Workers","--out",$OutputDirectory)
    if ($Refit) { $RunArgs += "--refit" }
    Invoke-BetterGarchPython -Arguments $RunArgs
    Invoke-BetterGarchPython -Arguments @("tools/compare_v7.py",$OutputDirectory)
}
finally {
    $env:PYTHONUTF8 = $OriginalUtf8
    $env:OPENBLAS_NUM_THREADS = $OriginalBlas
    $env:OMP_NUM_THREADS = $OriginalOmp
    Pop-Location
}
